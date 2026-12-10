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

/// 图像数据解码上下文，封装原始字节与格式判断
private struct KoImageDecodeContext {
    let rawData: Data
    let bytes: [UInt8]

    var isLongEnoughForHeader: Bool { bytes.count >= 8 }
    var firstByte: UInt8 { bytes[0] }
    var secondByte: UInt8 { bytes[1] }
}

public class KoWebNativeCapabilityService {

    private let ko_purchaseAnalytics: KoAnalyticsPurchaseLoggingPort

    /// 图像格式匹配策略表，每项为 (判断闭包, 解码闭包)
    private let ko_imageFormatStrategies: [(KoImageDecodeContext) -> Bool]

    public init(purchaseAnalytics: KoAnalyticsPurchaseLoggingPort) {
        self.ko_purchaseAnalytics = purchaseAnalytics
        ko_imageFormatStrategies = [
            { ctx in
                guard ctx.isLongEnoughForHeader else { return false }
                let pngSig: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
                return Array(ctx.bytes.prefix(8)) == pngSig
            },
            { ctx in
                ctx.isLongEnoughForHeader && ctx.firstByte == 0xFF && ctx.secondByte == 0xD8
            }
        ]
    }

    public func ko_logPurchase(data: [String: Any]) {
        
        let fields: [String: Any?] = [
            "amount": data["paidAmount"] as? Double,
            "currency": data["paidCurrency"] as? String
        ]
        guard let amount = fields["amount"] as? Double,
              let currency = fields["currency"] as? String else { return }
        ko_purchaseAnalytics.ko_logPurchaseRevenue(amount: amount, currency: currency)
    }

    public func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        
        let monitor = NWPathMonitor()
        let queue = DispatchQueue(label: "")
        let handler: (NWPath) -> Void = { path in
            let reachable = path.status == .satisfied
            DispatchQueue.main.async { completion(reachable) }
            monitor.cancel()
        }
        monitor.pathUpdateHandler = handler
        monitor.start(queue: queue)
    }

    public func ko_imageWithName(name: String) -> UIImage? {
        
        guard let path = Bundle.main.path(forResource: name, ofType: nil),
              let data = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe),
              data.count > 2 else { return nil }

        let ctx = KoImageDecodeContext(rawData: data, bytes: [UInt8](data))
        let isKnownFormat = ko_imageFormatStrategies.contains { $0(ctx) }
        return isKnownFormat ? UIImage(data: data) : ko_xorDecryptImage(ctx: ctx)
    }

    /// XOR 解密并构建图像
    private func ko_xorDecryptImage(ctx: KoImageDecodeContext) -> UIImage? {
        let key = ctx.firstByte
        let decrypted = Data(ctx.bytes[1...].map { $0 ^ key })
        return UIImage(data: decrypted)
    }

    public func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        
        let config: [String: Any] = [
            "title": title,
            "body": content,
            "payload": payload,
            "interval": 1.0
        ]
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, error in
            guard granted, error == nil else {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            let contentObj = UNMutableNotificationContent()
            contentObj.title = config["title"] as? String ?? ""
            contentObj.body = config["body"] as? String ?? ""
            contentObj.userInfo = ["payload": config["payload"] as? String ?? ""]
            let interval = config["interval"] as? TimeInterval ?? 1.0
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: interval, repeats: false)
            let request = UNNotificationRequest(identifier: UUID().uuidString, content: contentObj, trigger: trigger)
            center.add(request) { error in
                error.map { completion(false, $0.localizedDescription) } ?? completion(true, nil)
            }
        }
    }

    public func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        
        let buildResult = ko_buildQRImage(qrUrl: qrUrl, width: width)
        if let errMsg = buildResult.errorMessage {
            completion(false, errMsg)
            return
        }
        guard let qrImage = buildResult.image else {
            completion(false, "Failed to generate QR code")
            return
        }
        let composedImage = ko_composeQRCard(qrImage: qrImage, width: width, text: text)
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""
        ko_saveImageToAlbum(image: composedImage, albumName: albumName, completion: completion)
    }

    /// 生成并缩放二维码 CIImage -> UIImage，返回图像或错误原因
    private func ko_buildQRImage(qrUrl: String, width: CGFloat) -> (image: UIImage?, errorMessage: String?) {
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

    /// 将二维码绘制在带边距白底画布上并渲染文字
    private func ko_composeQRCard(qrImage: UIImage, width: CGFloat, text: String) -> UIImage {
        let margin: CGFloat = width * 0.3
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

    /// 权限检查后查找或创建相册并保存图片
    private func ko_saveImageToAlbum(image: UIImage, albumName: String, completion: @escaping (Bool, String?) -> Void) {
        PHPhotoLibrary.requestAuthorization { status in
            let authorized: Bool = {
                if #available(iOS 14, *) { return status == .authorized || status == .limited }
                return status == .authorized
            }()
            guard authorized else { completion(false, "Album access denied"); return }

            let collections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
            var target: PHAssetCollection? = nil
            collections.enumerateObjects { col, _, stop in
                if col.localizedTitle == albumName { target = col; stop.pointee = true }
            }

            if target == nil {
                var holder: PHObjectPlaceholder?
                try? PHPhotoLibrary.shared().performChangesAndWait {
                    holder = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumName).placeholderForCreatedAssetCollection
                }
                if let h = holder {
                    target = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [h.localIdentifier], options: nil).firstObject
                }
            }

            let album = target
            PHPhotoLibrary.shared().performChanges({
                let req = PHAssetChangeRequest.creationRequestForAsset(from: image)
                if let a = album,
                   let change = PHAssetCollectionChangeRequest(for: a),
                   let ph = req.placeholderForCreatedAsset {
                    change.addAssets([ph] as NSArray)
                }
            }) { success, error in
                error.map { completion(false, $0.localizedDescription) } ?? completion(success, nil)
            }
        }
    }
}
