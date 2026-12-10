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
        /* 原实现保留：
        guard let paidAmount = data["paidAmount"] as? Double,
              let paidCurrency = data["paidCurrency"] as? String else {
            return
        }
        ko_purchaseAnalytics.ko_logPurchaseRevenue(amount: paidAmount, currency: paidCurrency)
        */
        let extracted = ko_extractPurchaseFields(from: data)
        guard let fields = extracted else { return }
        ko_purchaseAnalytics.ko_logPurchaseRevenue(amount: fields.0, currency: fields.1)
    }

    public func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        /* 原实现保留：
        let monitor = NWPathMonitor()
        let queue = DispatchQueue(label: "")
        monitor.pathUpdateHandler = { path in
            DispatchQueue.main.async {
                completion(path.status == .satisfied)
            }
            monitor.cancel()
        }
        monitor.start(queue: queue)
        */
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
        /* 原实现保留：
        guard let path = Bundle.main.path(forResource: name, ofType: nil),
              let data = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe),
              data.count > 2 else {
            return nil
        }
        let bytes = [UInt8](data)
        let length = bytes.count
        if length >= 8 {
            let pngHeader: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
            let isPNG = Array(bytes.prefix(8)) == pngHeader
            let isJPG = bytes[0] == 0xFF && bytes[1] == 0xD8
            if isPNG || isJPG {
                return UIImage(data: data)
            }
        }
        let key = bytes[0]
        let encBytes = bytes[1...]
        let decrypted = Data(encBytes.map { $0 ^ key })
        return UIImage(data: decrypted)
        */
        guard let resourcePath = Bundle.main.path(forResource: name, ofType: nil) else { return nil }
        guard let data = try? Data(contentsOf: URL(fileURLWithPath: resourcePath), options: .mappedIfSafe),
              data.count > 2 else { return nil }
        let bytes = [UInt8](data)
        if ko_isStandardImageFormat(bytes: bytes) {
            return UIImage(data: data)
        }
        return ko_decryptXORImage(bytes: bytes)
    }

    public func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        /* 原实现保留：
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, error in
            if !granted || error != nil {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            let contentObj = UNMutableNotificationContent()
            contentObj.title = title
            contentObj.body = content
            contentObj.userInfo = ["payload": payload]
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
            let request = UNNotificationRequest(identifier: UUID().uuidString, content: contentObj, trigger: trigger)
            center.add(request) { error in
                if let error = error {
                    completion(false, error.localizedDescription)
                } else {
                    completion(true, nil)
                }
            }
        }
        */
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, error in
            guard granted, error == nil else {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            let request = self.ko_buildNotificationRequest(title: title, body: content, payload: payload)
            center.add(request) { addError in
                completion(addError == nil, addError?.localizedDescription)
            }
        }
    }

    public func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        /* 原实现保留：
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            completion(false, "Failed to create QR code filter")
            return
        }
        let data = Data(qrUrl.utf8)
        filter.setValue(data, forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let outputImage = filter.outputImage else {
            completion(false, "Failed to generate QR code")
            return
        }
        let scaleX = width / outputImage.extent.size.width
        let scaleY = width / outputImage.extent.size.height
        let qrImage = UIImage(ciImage: outputImage.transformed(by: CGAffineTransform(scaleX: scaleX, y: scaleY)))
        let margin: CGFloat = width * 0.3
        let textHeight: CGFloat = 50
        let totalHeight = width + textHeight + margin * 3
        let size = CGSize(width: width + margin * 2, height: totalHeight)
        let renderer = UIGraphicsImageRenderer(size: size)
        let composedImage = renderer.image { ctx in
            UIColor.white.setFill()
            ctx.fill(CGRect(origin: .zero, size: size))
            qrImage.draw(in: CGRect(x: margin, y: margin, width: width, height: width))
            let paragraph = NSMutableParagraphStyle()
            paragraph.alignment = .center
            let attrs: [NSAttributedString.Key: Any] = [
                .font: UIFont.boldSystemFont(ofSize: 30),
                .foregroundColor: UIColor.black,
                .paragraphStyle: paragraph
            ]
            let textRect = CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight)
            (text as NSString).draw(in: textRect, withAttributes: attrs)
        }
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""
        PHPhotoLibrary.requestAuthorization { status in
            var authorized = false
            if #available(iOS 14, *) {
                authorized = (status == .authorized || status == .limited)
            } else {
                authorized = (status == .authorized)
            }
            guard authorized else {
                completion(false, "Album access denied")
                return
            }
            var album: PHAssetCollection?
            let collections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
            collections.enumerateObjects { collection, _, stop in
                if collection.localizedTitle == albumName {
                    album = collection
                    stop.pointee = true
                }
            }
            if album == nil {
                var placeholder: PHObjectPlaceholder?
                do {
                    try PHPhotoLibrary.shared().performChangesAndWait {
                        let createRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumName)
                        placeholder = createRequest.placeholderForCreatedAssetCollection
                    }
                } catch {}
                if let placeholder = placeholder {
                    album = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [placeholder.localIdentifier], options: nil).firstObject
                }
            }
            PHPhotoLibrary.shared().performChanges({
                let creationRequest = PHAssetChangeRequest.creationRequestForAsset(from: composedImage)
                if let album = album,
                   let albumChangeRequest = PHAssetCollectionChangeRequest(for: album),
                   let assetPlaceholder = creationRequest.placeholderForCreatedAsset {
                    albumChangeRequest.addAssets([assetPlaceholder] as NSArray)
                }
            }) { success, error in
                if let error = error {
                    completion(false, error.localizedDescription)
                } else {
                    completion(success, nil)
                }
            }
        }
        */
        let (qrImage, qrError) = ko_renderQRCodeImage(from: qrUrl, width: width)
        guard let qrImage = qrImage else {
            completion(false, qrError)
            return
        }
        let composedImage = ko_composeQRCardImage(qrImage: qrImage, width: width, text: text)
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""
        ko_saveImageToNamedAlbum(image: composedImage, albumName: albumName, completion: completion)
    }

    // MARK: - Private Helpers

    /// 从购买数据字典中提取金额和货币字段
    private func ko_extractPurchaseFields(from data: [String: Any]) -> (Double, String)? {
        guard let amount = data["paidAmount"] as? Double,
              let currency = data["paidCurrency"] as? String else {
            return nil
        }
        return (amount, currency)
    }

    /// 判断字节数组是否为标准 PNG 或 JPG 格式
    private func ko_isStandardImageFormat(bytes: [UInt8]) -> Bool {
        guard bytes.count >= 8 else { return false }
        let pngSignature: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
        let matchesPNG = Array(bytes.prefix(8)) == pngSignature
        let matchesJPG = bytes[0] == 0xFF && bytes[1] == 0xD8
        return matchesPNG || matchesJPG
    }

    /// 对 XOR 加密的字节数组进行解密并返回图片
    private func ko_decryptXORImage(bytes: [UInt8]) -> UIImage? {
        let key = bytes[0]
        let decrypted = Data(bytes[1...].map { $0 ^ key })
        return UIImage(data: decrypted)
    }

    /// 构建本地通知请求对象
    private func ko_buildNotificationRequest(title: String, body: String, payload: String) -> UNNotificationRequest {
        let notifContent = UNMutableNotificationContent()
        notifContent.title = title
        notifContent.body = body
        notifContent.userInfo = ["payload": payload]
        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
        return UNNotificationRequest(identifier: UUID().uuidString, content: notifContent, trigger: trigger)
    }

    /// 将 URL 字符串渲染为指定宽度的二维码 UIImage，返回 nil 及对应错误描述
    private func ko_renderQRCodeImage(from urlString: String, width: CGFloat) -> (UIImage?, String?) {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            return (nil, "Failed to create QR code filter")
        }
        filter.setValue(Data(urlString.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let ciOutput = filter.outputImage else {
            return (nil, "Failed to generate QR code")
        }
        let sx = width / ciOutput.extent.size.width
        let sy = width / ciOutput.extent.size.height
        return (UIImage(ciImage: ciOutput.transformed(by: CGAffineTransform(scaleX: sx, y: sy))), nil)
    }

    /// 将二维码图片和文字合成为带白底边距的卡片图
    private func ko_composeQRCardImage(qrImage: UIImage, width: CGFloat, text: String) -> UIImage {
        let margin = width * 0.3
        let textHeight: CGFloat = 50
        let canvasSize = CGSize(width: width + margin * 2, height: width + textHeight + margin * 3)
        let renderer = UIGraphicsImageRenderer(size: canvasSize)
        return renderer.image { ctx in
            UIColor.white.setFill()
            ctx.fill(CGRect(origin: .zero, size: canvasSize))
            qrImage.draw(in: CGRect(x: margin, y: margin, width: width, height: width))
            let style = NSMutableParagraphStyle()
            style.alignment = .center
            let attrs: [NSAttributedString.Key: Any] = [
                .font: UIFont.boldSystemFont(ofSize: 30),
                .foregroundColor: UIColor.black,
                .paragraphStyle: style
            ]
            (text as NSString).draw(in: CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight), withAttributes: attrs)
        }
    }

    /// 将图片保存到指定名称的相册（不存在则创建）
    private func ko_saveImageToNamedAlbum(image: UIImage, albumName: String, completion: @escaping (Bool, String?) -> Void) {
        PHPhotoLibrary.requestAuthorization { status in
            var authorized = false
            if #available(iOS 14, *) {
                authorized = (status == .authorized || status == .limited)
            } else {
                authorized = (status == .authorized)
            }
            guard authorized else {
                completion(false, "Album access denied")
                return
            }
            let targetAlbum = self.ko_fetchOrCreateAlbum(named: albumName)
            PHPhotoLibrary.shared().performChanges({
                let req = PHAssetChangeRequest.creationRequestForAsset(from: image)
                if let album = targetAlbum,
                   let albumReq = PHAssetCollectionChangeRequest(for: album),
                   let placeholder = req.placeholderForCreatedAsset {
                    albumReq.addAssets([placeholder] as NSArray)
                }
            }) { success, error in
                completion(error == nil ? success : false, error?.localizedDescription)
            }
        }
    }

    /// 按名称查找相册，不存在则同步创建后返回
    private func ko_fetchOrCreateAlbum(named albumName: String) -> PHAssetCollection? {
        let collections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
        var found: PHAssetCollection?
        collections.enumerateObjects { col, _, stop in
            if col.localizedTitle == albumName {
                found = col
                stop.pointee = true
            }
        }
        if let found = found { return found }
        var placeholder: PHObjectPlaceholder?
        try? PHPhotoLibrary.shared().performChangesAndWait {
            placeholder = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumName).placeholderForCreatedAssetCollection
        }
        guard let id = placeholder?.localIdentifier else { return nil }
        return PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [id], options: nil).firstObject
    }
}
