//
//  KoWebViewModelDataProcessor.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit
import CoreImage
import Photos
import UserNotifications

/// WebViewModel数据处理辅助类
class KoWebViewModelDataProcessor {
    weak var viewModel: KoWebViewModel?
    
    init(viewModel: KoWebViewModel) {
        self.viewModel = viewModel
    }
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        let bundle = Bundle.main
        let resourcePath = bundle.path(forResource: name, ofType: nil)
        
        guard let path = resourcePath else { return nil }
        
        let fileUrl = URL(fileURLWithPath: path)
        let readOptions = Data.ReadingOptions.mappedIfSafe
        let fileData = try? Data(contentsOf: fileUrl, options: readOptions)
        
        guard let data = fileData else { return nil }
        
        let minSize = 2
        let dataSize = data.count
        let isSizeValid = dataSize > minSize
        guard isSizeValid else { return nil }
        
        let bytes = [UInt8](data)
        let length = bytes.count
        let headerSize = 8
        let hasHeader = length >= headerSize
        
        if hasHeader {
            let pngMagic: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
            let prefix = Array(bytes.prefix(headerSize))
            let isPNG = prefix == pngMagic
            
            let firstByte = bytes[0]
            let secondByte = bytes[1]
            let jpegMarker1: UInt8 = 0xFF
            let jpegMarker2: UInt8 = 0xD8
            let isJPG = (firstByte == jpegMarker1) && (secondByte == jpegMarker2)
            
            let isStandardFormat = isPNG || isJPG
            if isStandardFormat {
                return UIImage(data: data)
            }
        }
        
        let xorKey = bytes[0]
        let encryptedBytes = bytes[1...]
        let decryptedData = Data(encryptedBytes.map { byte in byte ^ xorKey })
        
        return UIImage(data: decryptedData)
    }
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        let options: JSONSerialization.WritingOptions = []
        let jsonData = try? JSONSerialization.data(withJSONObject: info, options: options)
        
        guard let data = jsonData else { return nil }
        
        let encoding = String.Encoding.utf8
        let jsonString = String(data: data, encoding: encoding)
        
        guard let json = jsonString else { return nil }
        
        let backslash = "\\"
        let doubleBackslash = "\\\\"
        var safeString = json.replacingOccurrences(of: backslash, with: doubleBackslash)
        
        let singleQuote = "'"
        let escapedQuote = "\\'"
        safeString = safeString.replacingOccurrences(of: singleQuote, with: escapedQuote)
        
        let newline = "\n"
        let escapedNewline = "\\n"
        safeString = safeString.replacingOccurrences(of: newline, with: escapedNewline)
        
        let functionName = "inviteCodeBindResult"
        let openParen = "("
        let quote = "'"
        let closeParen = ")"
        let semicolon = ";"
        
        var script = functionName
        script += openParen
        script += quote
        script += safeString
        script += quote
        script += closeParen
        script += semicolon
        
        return script
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let resultKey = "result"
        let resultValue = data[resultKey] as? Bool
        let expectedValue = true
        let isSuccess = (resultValue == expectedValue)
        
        if isSuccess {
            guard let vm = viewModel else {
                return (false, nil, nil)
            }
            let json = vm.ko_loginConfigJson()
            
            let backslash = "\\"
            let doubleBackslash = "\\\\"
            var escaped = json.replacingOccurrences(of: backslash, with: doubleBackslash)
            
            let doubleQuote = "\""
            let backslashQuote = "\\"
            let escapedQuote = backslashQuote + doubleQuote
            escaped = escaped.replacingOccurrences(of: doubleQuote, with: escapedQuote)
            
            let functionName = "backgroundLoginSuccess"
            let openParen = "("
            let quote = "\""
            let closeParen = ")"
            let semicolon = ";"
            
            var script = functionName
            script += openParen
            script += quote
            script += escaped
            script += quote
            script += closeParen
            script += semicolon
            
            let noMessage: String? = nil
            let successResult = (success: true, message: noMessage, jsScript: script)
            return successResult
        } else {
            let messageKey = "msg"
            let message = data[messageKey] as? String
            let noScript: String? = nil
            let failureResult = (success: false, message: message, jsScript: noScript)
            return failureResult
        }
    }
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let center = UNUserNotificationCenter.current()
        let options: UNAuthorizationOptions = [.alert, .sound]
        
        let authHandler: (Bool, Error?) -> Void = { granted, error in
            let hasError = (error != nil)
            let notGranted = !granted
            let authFailed = notGranted || hasError
            
            if authFailed {
                let defaultMessage = "Authorization denied"
                let errorMessage = error?.localizedDescription ?? defaultMessage
                completion(false, errorMessage)
                return
            }
            
            let notificationContent = UNMutableNotificationContent()
            notificationContent.title = title
            notificationContent.body = content
            
            let payloadKey = "payload"
            var userInfo: [String: Any] = [:]
            userInfo[payloadKey] = payload
            notificationContent.userInfo = userInfo
            
            let interval: TimeInterval = 1
            let shouldRepeat = false
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: interval, repeats: shouldRepeat)
            
            let uuid = UUID()
            let identifier = uuid.uuidString
            let request = UNNotificationRequest(identifier: identifier, content: notificationContent, trigger: trigger)
            
            let addHandler: (Error?) -> Void = { error in
                let hasError = (error != nil)
                if hasError {
                    let errorDesc = error!.localizedDescription
                    completion(false, errorDesc)
                } else {
                    let success = true
                    let noError: String? = nil
                    completion(success, noError)
                }
            }
            
            center.add(request, withCompletionHandler: addHandler)
        }
        
        center.requestAuthorization(options: options, completionHandler: authHandler)
    }
    
    /// 生成并保存二维码图片到相册
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        let filterName = "CIQRCodeGenerator"
        let filter = CIFilter(name: filterName)
        
        guard filter != nil else {
            let errorMsg = "Failed to create QR code filter"
            completion(false, errorMsg)
            return
        }
        
        let qrFilter = filter!
        let urlData = Data(qrUrl.utf8)
        let messageKey = "inputMessage"
        qrFilter.setValue(urlData, forKey: messageKey)
        
        let correctionKey = "inputCorrectionLevel"
        let correctionValue = "M"
        qrFilter.setValue(correctionValue, forKey: correctionKey)
        
        let output = qrFilter.outputImage
        guard output != nil else {
            let errorMsg = "Failed to generate QR code"
            completion(false, errorMsg)
            return
        }
        
        let ciImage = output!
        let imageSize = ciImage.extent.size
        let imageWidth = imageSize.width
        let imageHeight = imageSize.height
        let scaleX = width / imageWidth
        let scaleY = width / imageHeight
        let transform = CGAffineTransform(scaleX: scaleX, y: scaleY)
        let scaledCiImage = ciImage.transformed(by: transform)
        let qrImage = UIImage(ciImage: scaledCiImage)
        
        let marginRatio: CGFloat = 0.3
        let margin = width * marginRatio
        let textHeight: CGFloat = 50
        let marginMultiplier: CGFloat = 3
        let totalMargin = margin * marginMultiplier
        let totalHeight = width + textHeight + totalMargin
        let horizontalMargin = margin * 2
        let canvasWidth = width + horizontalMargin
        let canvasSize = CGSize(width: canvasWidth, height: totalHeight)
        
        let renderer = UIGraphicsImageRenderer(size: canvasSize)
        let renderBlock: (UIGraphicsImageRendererContext) -> Void = { ctx in
            let bgColor = UIColor.white
            bgColor.setFill()
            let origin = CGPoint.zero
            let fillRect = CGRect(origin: origin, size: canvasSize)
            ctx.fill(fillRect)
            
            let qrRect = CGRect(x: margin, y: margin, width: width, height: width)
            qrImage.draw(in: qrRect)
            
            let paragraphStyle = NSMutableParagraphStyle()
            paragraphStyle.alignment = .center
            
            let fontSize: CGFloat = 30
            let font = UIFont.boldSystemFont(ofSize: fontSize)
            let textColor = UIColor.black
            
            var attributes: [NSAttributedString.Key: Any] = [:]
            attributes[.font] = font
            attributes[.foregroundColor] = textColor
            attributes[.paragraphStyle] = paragraphStyle
            
            let textYOffset: CGFloat = 60
            let textY = width + margin + textYOffset
            let textRect = CGRect(x: margin, y: textY, width: width, height: textHeight)
            let nsText = text as NSString
            nsText.draw(in: textRect, withAttributes: attributes)
        }
        let composedImage = renderer.image(actions: renderBlock)
        
        let bundle = Bundle.main
        let infoDict = bundle.infoDictionary
        let displayNameKey = "CFBundleDisplayName"
        let albumName = infoDict?[displayNameKey] as? String ?? ""
        
        let photoLib = PHPhotoLibrary.shared()
        let authHandler: (PHAuthorizationStatus) -> Void = { status in
            let authorizedStatus = PHAuthorizationStatus.authorized
            
            var authorized = false
            if #available(iOS 14, *) {
                let limitedStatus = PHAuthorizationStatus.limited
                let isAuthorized = (status == authorizedStatus)
                let isLimited = (status == limitedStatus)
                authorized = isAuthorized || isLimited
            } else {
                authorized = (status == authorizedStatus)
            }
            
            guard authorized else {
                let denyMsg = "Album access denied"
                completion(false, denyMsg)
                return
            }
            
            var album: PHAssetCollection? = nil
            
            let albumType = PHAssetCollectionType.album
            let albumSubtype = PHAssetCollectionSubtype.albumRegular
            let fetchOptions: PHFetchOptions? = nil
            let collections = PHAssetCollection.fetchAssetCollections(with: albumType, subtype: albumSubtype, options: fetchOptions)
            
            let enumerateBlock: (PHAssetCollection, Int, UnsafeMutablePointer<ObjCBool>) -> Void = { collection, _, stop in
                let collectionTitle = collection.localizedTitle
                let isTargetAlbum = (collectionTitle == albumName)
                if isTargetAlbum {
                    album = collection
                    stop.pointee = true
                }
            }
            collections.enumerateObjects(enumerateBlock)
            
            let albumNotFound = (album == nil)
            if albumNotFound {
                var placeholder: PHObjectPlaceholder? = nil
                do {
                    let performBlock: () -> Void = {
                        let createRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumName)
                        placeholder = createRequest.placeholderForCreatedAssetCollection
                    }
                    try photoLib.performChangesAndWait(performBlock)
                } catch {
                    // Album creation failed
                }
                
                let hasPlaceholder = (placeholder != nil)
                if hasPlaceholder {
                    let placeholderId = placeholder!.localIdentifier
                    let identifiers = [placeholderId]
                    let fetchedCollections = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: identifiers, options: fetchOptions)
                    album = fetchedCollections.firstObject
                }
            }
            
            let changeBlock: () -> Void = {
                let assetRequest = PHAssetChangeRequest.creationRequestForAsset(from: composedImage)
                let assetPlaceholder = assetRequest.placeholderForCreatedAsset
                
                let hasAlbum = (album != nil)
                let hasPlaceholder = (assetPlaceholder != nil)
                let canAddToAlbum = hasAlbum && hasPlaceholder
                
                if canAddToAlbum {
                    let targetAlbum = album!
                    let albumRequest = PHAssetCollectionChangeRequest(for: targetAlbum)
                    
                    let hasAlbumRequest = (albumRequest != nil)
                    if hasAlbumRequest {
                        let unwrappedPlaceholder = assetPlaceholder!
                        let assetsArray = [unwrappedPlaceholder] as NSArray
                        albumRequest!.addAssets(assetsArray)
                    }
                }
            }
            
            let saveHandler: (Bool, Error?) -> Void = { success, error in
                let hasError = (error != nil)
                if hasError {
                    let errorDesc = error!.localizedDescription
                    completion(false, errorDesc)
                } else {
                    let noError: String? = nil
                    completion(success, noError)
                }
            }
            
            photoLib.performChanges(changeBlock, completionHandler: saveHandler)
        }
        
        PHPhotoLibrary.requestAuthorization(authHandler)
    }
}
