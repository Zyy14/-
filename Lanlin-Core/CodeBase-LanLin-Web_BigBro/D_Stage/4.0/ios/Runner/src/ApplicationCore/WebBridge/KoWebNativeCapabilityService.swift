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
        guard let paidAmount = data["paidAmount"] as? Double,
              let paidCurrency = data["paidCurrency"] as? String else {
            return
        }
        ko_purchaseAnalytics.ko_logPurchaseRevenue(amount: paidAmount, currency: paidCurrency)
    }

    public func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let monitor = NWPathMonitor()
        let queue = DispatchQueue(label: "")

        monitor.pathUpdateHandler = { path in
            DispatchQueue.main.async {
                completion(path.status == .satisfied)
            }
            monitor.cancel()
        }

        monitor.start(queue: queue)
    }

    public func ko_imageWithName(name: String) -> UIImage? {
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
    }

    public func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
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
    }

    public func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            completion(false, "Failed to create QR code filter")
            return
        }
        filter.setValue(Data(qrUrl.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let outputImage = filter.outputImage else {
            completion(false, "Failed to generate QR code")
            return
        }

        let qrImage = Self.ko_uiImage(from: outputImage, targetWidth: width)
        let composedImage = Self.ko_posterImage(qrImage: qrImage, width: width, caption: text)
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""

        Self.ko_saveImageToPhotoLibrary(composedImage, albumName: albumName, completion: completion)
    }
}

// MARK: - QR 海报与相册（`KoWebNativeCapabilityService` 私有）

private extension KoWebNativeCapabilityService {

    static func ko_uiImage(from outputImage: CIImage, targetWidth width: CGFloat) -> UIImage {
        let scaleX = width / outputImage.extent.size.width
        let scaleY = width / outputImage.extent.size.height
        let scaled = outputImage.transformed(by: CGAffineTransform(scaleX: scaleX, y: scaleY))
        return UIImage(ciImage: scaled)
    }

    static func ko_posterImage(qrImage: UIImage, width: CGFloat, caption: String) -> UIImage {
        let margin: CGFloat = width * 0.3
        let textHeight: CGFloat = 50
        let totalHeight = width + textHeight + margin * 3
        let size = CGSize(width: width + margin * 2, height: totalHeight)

        let renderer = UIGraphicsImageRenderer(size: size)
        return renderer.image { ctx in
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
            (caption as NSString).draw(in: textRect, withAttributes: attrs)
        }
    }

    static func ko_isPhotoLibraryAuthorized(_ status: PHAuthorizationStatus) -> Bool {
        if #available(iOS 14, *) {
            return status == .authorized || status == .limited
        }
        return status == .authorized
    }

    static func ko_fetchOrCreateAlbum(named albumName: String) -> PHAssetCollection? {
        let collections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
        var album: PHAssetCollection?
        collections.enumerateObjects { collection, _, stop in
            if collection.localizedTitle == albumName {
                album = collection
                stop.pointee = true
            }
        }
        if album != nil {
            return album
        }

        var placeholder: PHObjectPlaceholder?
        do {
            try PHPhotoLibrary.shared().performChangesAndWait {
                let createRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumName)
                placeholder = createRequest.placeholderForCreatedAssetCollection
            }
        } catch {
            return nil
        }
        guard let placeholder = placeholder else { return nil }
        return PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [placeholder.localIdentifier], options: nil).firstObject
    }

    static func ko_saveImageToPhotoLibrary(_ image: UIImage, albumName: String, completion: @escaping (Bool, String?) -> Void) {
        PHPhotoLibrary.requestAuthorization { status in
            guard ko_isPhotoLibraryAuthorized(status) else {
                completion(false, "Album access denied")
                return
            }

            let album = ko_fetchOrCreateAlbum(named: albumName)

            PHPhotoLibrary.shared().performChanges({
                let creationRequest = PHAssetChangeRequest.creationRequestForAsset(from: image)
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
    }
}
