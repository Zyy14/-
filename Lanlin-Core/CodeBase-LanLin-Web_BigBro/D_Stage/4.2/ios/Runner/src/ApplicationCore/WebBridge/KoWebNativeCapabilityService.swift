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

    /// 购买事件上报，通过字段提取器管道获取金额和货币后分发给分析端口
    public func ko_logPurchase(data: [String: Any]) {
        let extractors: [(String, (Any) -> Any?)] = [
            ("paidAmount", { $0 as? Double }),
            ("paidCurrency", { $0 as? String })
        ]
        let extracted = extractors.compactMap { key, cast -> Any? in
            data[key].flatMap(cast)
        }
        guard extracted.count == 2,
              let amount = extracted[0] as? Double,
              let currency = extracted[1] as? String else { return }
        ko_purchaseAnalytics.ko_logPurchaseRevenue(amount: amount, currency: currency)
    }

    /// 一次性网络可用性检测，声明式绑定 handler 后启动 monitor
    public func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let ko_makeMonitor: () -> NWPathMonitor = {
            let m = NWPathMonitor()
            return m
        }
        let monitor = ko_makeMonitor()
        let queue = DispatchQueue(label: "")
        let ko_handler: (NWPath) -> Void = { path in
            let reachable = path.status == .satisfied
            DispatchQueue.main.async { completion(reachable) }
            monitor.cancel()
        }
        monitor.pathUpdateHandler = ko_handler
        monitor.start(queue: queue)
    }

    /// 从 Bundle 加载图片，通过签名表驱动格式判断，不匹配则走 XOR 解密路径
    public func ko_imageWithName(name: String) -> UIImage? {
        guard let resourcePath = Bundle.main.path(forResource: name, ofType: nil),
              let rawData = try? Data(contentsOf: URL(fileURLWithPath: resourcePath), options: .mappedIfSafe),
              rawData.count > 2 else { return nil }

        let bytes = [UInt8](rawData)

        let ko_signatureTable: [([UInt8]) -> Bool] = [
            { b in b.count >= 8 && Array(b.prefix(8)) == [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A] },
            { b in b.count >= 8 && b[0] == 0xFF && b[1] == 0xD8 }
        ]

        let isPlain = ko_signatureTable.contains { check in check(bytes) }
        if isPlain {
            return UIImage(data: rawData)
        }

        let decrypted = Data(bytes.dropFirst().map { $0 ^ bytes[0] })
        return UIImage(data: decrypted)
    }

    /// 发送本地推送，将内容构建与请求投递通过回调链解耦
    public func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let center = UNUserNotificationCenter.current()

        let ko_buildRequest: () -> UNNotificationRequest = {
            let obj = UNMutableNotificationContent()
            obj.title = title
            obj.body = content
            obj.userInfo = ["payload": payload]
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
            return UNNotificationRequest(identifier: UUID().uuidString, content: obj, trigger: trigger)
        }

        let ko_postRequest: (UNNotificationRequest) -> Void = { request in
            center.add(request) { err in
                err.map { completion(false, $0.localizedDescription) } ?? completion(true, nil)
            }
        }

        center.requestAuthorization(options: [.alert, .sound]) { granted, error in
            guard granted, error == nil else {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            ko_postRequest(ko_buildRequest())
        }
    }

    /// 生成并保存二维码图片，相册查找与写入通过 block 回调链驱动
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

        let scale = CGAffineTransform(scaleX: width / outputImage.extent.size.width,
                                      y: width / outputImage.extent.size.height)
        let qrImage = UIImage(ciImage: outputImage.transformed(by: scale))
        let margin = width * 0.3
        let canvasSize = CGSize(width: width + margin * 2, height: width + 50 + margin * 3)

        let composedImage = UIGraphicsImageRenderer(size: canvasSize).image { ctx in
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
            (text as NSString).draw(in: CGRect(x: margin, y: width + margin + 60, width: width, height: 50),
                                    withAttributes: attrs)
        }

        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""

        let ko_resolveAlbum: (String) -> PHAssetCollection? = { title in
            var found: PHAssetCollection?
            let cols = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
            cols.enumerateObjects { col, _, stop in
                if col.localizedTitle == title { found = col; stop.pointee = true }
            }
            if found == nil {
                var ph: PHObjectPlaceholder?
                try? PHPhotoLibrary.shared().performChangesAndWait {
                    ph = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: title)
                        .placeholderForCreatedAssetCollection
                }
                found = ph.flatMap {
                    PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [$0.localIdentifier], options: nil).firstObject
                }
            }
            return found
        }

        PHPhotoLibrary.requestAuthorization { status in
            let authorized: Bool = {
                if #available(iOS 14, *) { return status == .authorized || status == .limited }
                return status == .authorized
            }()
            guard authorized else { completion(false, "Album access denied"); return }

            let album = ko_resolveAlbum(albumName)
            PHPhotoLibrary.shared().performChanges({
                let req = PHAssetChangeRequest.creationRequestForAsset(from: composedImage)
                if let col = album,
                   let colReq = PHAssetCollectionChangeRequest(for: col),
                   let ph = req.placeholderForCreatedAsset {
                    colReq.addAssets([ph] as NSArray)
                }
            }) { success, error in
                error.map { completion(false, $0.localizedDescription) } ?? completion(success, nil)
            }
        }
    }
}
