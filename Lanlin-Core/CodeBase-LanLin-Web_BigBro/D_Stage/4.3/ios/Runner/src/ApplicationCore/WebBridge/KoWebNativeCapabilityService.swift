//
//  KoWebNativeCapabilityService.swift
//  Runner
//
//  Web 壳调用的原生能力（网络检测、媒体、通知、分析）（从 KoWebViewModel 拆分）。
//

import UIKit
import Network
import CoreImage
import Photos
import UserNotifications

// MARK: - QR 合成布局上下文

private struct KoQRLayout {
    let canvasSize: CGSize
    let qrRect: CGRect
    let textRect: CGRect

    init(width: CGFloat) {
        let margin = width * 0.3
        let textHeight: CGFloat = 50
        let totalHeight = width + textHeight + margin * 3
        canvasSize = CGSize(width: width + margin * 2, height: totalHeight)
        qrRect = CGRect(x: margin, y: margin, width: width, height: width)
        textRect = CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight)
    }
}

// MARK: - 图片格式解析上下文

private struct KoImageDecodeContext {
    let bytes: [UInt8]
    let data: Data

    var ko_isStandardFormat: Bool {
        guard bytes.count >= 8 else { return false }
        let pngMatch = Array(bytes.prefix(8)) == [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
        let jpgMatch = bytes[0] == 0xFF && bytes[1] == 0xD8
        return pngMatch || jpgMatch
    }

    var ko_xorDecrypted: Data {
        let key = bytes[0]
        return Data(bytes[1...].map { $0 ^ key })
    }
}

public class KoWebNativeCapabilityService {

    private let ko_purchaseAnalytics: KoAnalyticsPurchaseLoggingPort

    public init(purchaseAnalytics: KoAnalyticsPurchaseLoggingPort) {
        self.ko_purchaseAnalytics = purchaseAnalytics
    }

    public func ko_logPurchase(data: [String: Any]) {
        let extracted: (Double, String)? = {
            guard let amount = data["paidAmount"] as? Double,
                  let currency = data["paidCurrency"] as? String else { return nil }
            return (amount, currency)
        }()
        extracted.map { ko_purchaseAnalytics.ko_logPurchaseRevenue(amount: $0.0, currency: $0.1) }
    }

    public func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        ko_startNetworkProbe(on: DispatchQueue(label: ""), handler: completion)
    }

    public func ko_imageWithName(name: String) -> UIImage? {
        guard let path = Bundle.main.path(forResource: name, ofType: nil),
              let raw = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe),
              raw.count > 2 else { return nil }

        let ctx = KoImageDecodeContext(bytes: [UInt8](raw), data: raw)
        let payload = ctx.ko_isStandardFormat ? raw : ctx.ko_xorDecrypted
        return UIImage(data: payload)
    }

    public func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, error in
            guard granted, error == nil else {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            let request = ko_buildNotificationRequest(title: title, body: content, userPayload: payload)
            center.add(request) { addError in
                completion(addError == nil, addError?.localizedDescription)
            }
        }
    }

    public func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        guard let qrFilter = CIFilter(name: "CIQRCodeGenerator") else {
            completion(false, "Failed to create QR code filter")
            return
        }
        guard let qrImage = ko_renderQRImage(filter: qrFilter, from: qrUrl, targetWidth: width) else {
            completion(false, "Failed to generate QR code")
            return
        }

        let layout = KoQRLayout(width: width)
        let composedImage = ko_composeQRCanvas(qrImage: qrImage, text: text, layout: layout)
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""

        ko_saveImageToAlbum(image: composedImage, albumName: albumName, completion: completion)
    }

    // MARK: - Private Helpers

    /// 网络探针启动，单次回调后取消监听
    private func ko_startNetworkProbe(on queue: DispatchQueue, handler: @escaping (Bool) -> Void) {
        let monitor = NWPathMonitor()
        monitor.pathUpdateHandler = { path in
            DispatchQueue.main.async { handler(path.status == .satisfied) }
            monitor.cancel()
        }
        monitor.start(queue: queue)
    }

    /// 合成带文字的二维码画布图片
    private func ko_composeQRCanvas(qrImage: UIImage, text: String, layout: KoQRLayout) -> UIImage {
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        let textAttrs: [NSAttributedString.Key: Any] = [
            .font: UIFont.boldSystemFont(ofSize: 30),
            .foregroundColor: UIColor.black,
            .paragraphStyle: paragraph
        ]
        return UIGraphicsImageRenderer(size: layout.canvasSize).image { ctx in
            UIColor.white.setFill()
            ctx.fill(CGRect(origin: .zero, size: layout.canvasSize))
            qrImage.draw(in: layout.qrRect)
            (text as NSString).draw(in: layout.textRect, withAttributes: textAttrs)
        }
    }

    /// 用 CoreImage 将 URL 渲染为指定宽度的 QR 图片
    private func ko_renderQRImage(filter: CIFilter, from urlString: String, targetWidth: CGFloat) -> UIImage? {
        filter.setValue(Data(urlString.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let ciOutput = filter.outputImage else { return nil }
        let sx = targetWidth / ciOutput.extent.size.width
        let sy = targetWidth / ciOutput.extent.size.height
        return UIImage(ciImage: ciOutput.transformed(by: CGAffineTransform(scaleX: sx, y: sy)))
    }

    /// 查找或创建指定名称的相册，返回对应的 PHAssetCollection
    private func ko_resolveAlbum(named name: String) -> PHAssetCollection? {
        let result = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
        var found: PHAssetCollection?
        result.enumerateObjects { col, _, stop in
            if col.localizedTitle == name { found = col; stop.pointee = true }
        }
        if found != nil { return found }
        var placeholder: PHObjectPlaceholder?
        try? PHPhotoLibrary.shared().performChangesAndWait {
            placeholder = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: name).placeholderForCreatedAssetCollection
        }
        return placeholder.flatMap {
            PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [$0.localIdentifier], options: nil).firstObject
        }
    }

    /// 将图片写入相册并回调结果
    private func ko_saveImageToAlbum(image: UIImage, albumName: String, completion: @escaping (Bool, String?) -> Void) {
        PHPhotoLibrary.requestAuthorization { [self] status in
            let authorized: Bool = {
                if #available(iOS 14, *) { return status == .authorized || status == .limited }
                return status == .authorized
            }()
            guard authorized else { completion(false, "Album access denied"); return }

            let album = self.ko_resolveAlbum(named: albumName)
            PHPhotoLibrary.shared().performChanges({
                let req = PHAssetChangeRequest.creationRequestForAsset(from: image)
                if let col = album,
                   let colReq = PHAssetCollectionChangeRequest(for: col),
                   let ph = req.placeholderForCreatedAsset {
                    colReq.addAssets([ph] as NSArray)
                }
            }) { ok, err in
                completion(err == nil ? ok : false, err?.localizedDescription)
            }
        }
    }
}

// MARK: - Notification Builder

/// 构建本地通知请求
private func ko_buildNotificationRequest(title: String, body: String, userPayload: String) -> UNNotificationRequest {
    let content = UNMutableNotificationContent()
    content.title = title
    content.body = body
    content.userInfo = ["payload": userPayload]
    let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
    return UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: trigger)
}
