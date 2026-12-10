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

public class KoWebNativeCapabilityService {

    private let ko_purchaseAnalytics: KoAnalyticsPurchaseLoggingPort

    public init(purchaseAnalytics: KoAnalyticsPurchaseLoggingPort) {
        self.ko_purchaseAnalytics = purchaseAnalytics
    }

    public func ko_logPurchase(data: [String: Any]) {
        let fields: [(key: String, value: Any?)] = [
            ("paidAmount", data["paidAmount"]),
            ("paidCurrency", data["paidCurrency"])
        ]
        let extracted = fields.compactMap { $0.value }
        guard extracted.count == fields.count,
              let paidAmount = extracted[0] as? Double,
              let paidCurrency = extracted[1] as? String else {
            return
        }
        ko_purchaseAnalytics.ko_logPurchaseRevenue(amount: paidAmount, currency: paidCurrency)
    }

    public func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let monitor = NWPathMonitor()
        let deliver: (NWPath) -> Void = { path in
            let reachable = path.status == .satisfied
            DispatchQueue.main.async { completion(reachable) }
            monitor.cancel()
        }
        monitor.pathUpdateHandler = deliver
        monitor.start(queue: DispatchQueue(label: ""))
    }

    public func ko_imageWithName(name: String) -> UIImage? {
        let loadResult: (path: String, data: Data)? = Bundle.main.path(forResource: name, ofType: nil)
            .flatMap { p in (try? Data(contentsOf: URL(fileURLWithPath: p), options: .mappedIfSafe)).map { (p, $0) } }

        guard let (_, data) = loadResult, data.count > 2 else { return nil }

        let bytes = [UInt8](data)

        let formatChecks: [(String, () -> Bool)] = [
            ("png", { bytes.count >= 8 && Array(bytes.prefix(8)) == [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A] }),
            ("jpg", { bytes.count >= 2 && bytes[0] == 0xFF && bytes[1] == 0xD8 })
        ]

        let isPlainImage = formatChecks.contains { _, check in check() }
        if isPlainImage {
            return UIImage(data: data)
        }

        return [bytes[0]].flatMap { key in
            [Data(bytes[1...].map { $0 ^ key })]
        }.compactMap { UIImage(data: $0) }.first
    }

    /// 构建通知内容对象
    private func ko_buildNotificationContent(params: [String: String]) -> UNMutableNotificationContent {
        let obj = UNMutableNotificationContent()
        obj.title = params["title"] ?? ""
        obj.body = params["body"] ?? ""
        obj.userInfo = ["payload": params["payload"] ?? ""]
        return obj
    }

    /// 投递通知请求到系统
    private func ko_scheduleNotificationRequest(content: UNMutableNotificationContent, completion: @escaping (Bool, String?) -> Void) {
        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
        let request = UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: trigger)
        UNUserNotificationCenter.current().add(request) { err in
            err.map { completion(false, $0.localizedDescription) } ?? completion(true, nil)
        }
    }

    public func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { granted, error in
            guard granted, error == nil else {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            let params: [String: String] = ["title": title, "body": content, "payload": payload]
            let notifContent = self.ko_buildNotificationContent(params: params)
            self.ko_scheduleNotificationRequest(content: notifContent, completion: completion)
        }
    }

    /// 用 CIFilter 生成并缩放二维码图像，失败时通过 map 返回错误信息
    private func ko_renderQRCodeImage(qrUrl: String, width: CGFloat) -> (image: UIImage?, error: String?) {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            return (nil, "Failed to create QR code filter")
        }
        filter.setValue(Data(qrUrl.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let output = filter.outputImage else {
            return (nil, "Failed to generate QR code")
        }
        let sx = width / output.extent.size.width
        let sy = width / output.extent.size.height
        return (UIImage(ciImage: output.transformed(by: CGAffineTransform(scaleX: sx, y: sy))), nil)
    }

    /// 将二维码图像与文字合成到白色画布
    private func ko_composeQRCanvas(qrImage: UIImage, width: CGFloat, text: String) -> UIImage {
        let margin = width * 0.3
        let textHeight: CGFloat = 50
        let size = CGSize(width: width + margin * 2, height: width + textHeight + margin * 3)
        return UIGraphicsImageRenderer(size: size).image { ctx in
            UIColor.white.setFill()
            ctx.fill(CGRect(origin: .zero, size: size))
            qrImage.draw(in: CGRect(x: margin, y: margin, width: width, height: width))
            let para = NSMutableParagraphStyle()
            para.alignment = .center
            let attrs: [NSAttributedString.Key: Any] = [
                .font: UIFont.boldSystemFont(ofSize: 30),
                .foregroundColor: UIColor.black,
                .paragraphStyle: para
            ]
            (text as NSString).draw(in: CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight), withAttributes: attrs)
        }
    }

    /// 找到或创建指定名称的相册
    private func ko_resolveOrCreateAlbum(named albumName: String) -> PHAssetCollection? {
        let collections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
        var found: PHAssetCollection?
        collections.enumerateObjects { col, _, stop in
            if col.localizedTitle == albumName { found = col; stop.pointee = true }
        }
        if let found = found { return found }
        var placeholder: PHObjectPlaceholder?
        try? PHPhotoLibrary.shared().performChangesAndWait {
            placeholder = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumName).placeholderForCreatedAssetCollection
        }
        return placeholder.flatMap { PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [$0.localIdentifier], options: nil).firstObject }
    }

    public func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        let renderResult = ko_renderQRCodeImage(qrUrl: qrUrl, width: width)
        guard let qrImage = renderResult.image else {
            completion(false, renderResult.error)
            return
        }

        let composedImage = ko_composeQRCanvas(qrImage: qrImage, width: width, text: text)
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""

        PHPhotoLibrary.requestAuthorization { status in
            var authorized = false
            if #available(iOS 14, *) {
                authorized = status == .authorized || status == .limited
            } else {
                authorized = status == .authorized
            }
            guard authorized else { completion(false, "Album access denied"); return }

            let album = self.ko_resolveOrCreateAlbum(named: albumName)

            PHPhotoLibrary.shared().performChanges({
                let req = PHAssetChangeRequest.creationRequestForAsset(from: composedImage)
                if let album = album,
                   let albumReq = PHAssetCollectionChangeRequest(for: album),
                   let placeholder = req.placeholderForCreatedAsset {
                    albumReq.addAssets([placeholder] as NSArray)
                }
            }) { success, error in
                error.map { completion(false, $0.localizedDescription) } ?? completion(success, nil)
            }
        }
    }
}
