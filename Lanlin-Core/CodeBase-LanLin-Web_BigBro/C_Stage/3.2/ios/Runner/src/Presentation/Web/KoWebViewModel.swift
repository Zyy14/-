//
//  KoWebViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit
import WebKit
import Network
import CoreImage
import Photos
import UserNotifications

/// Web视图ViewModel
public class KoWebViewModel: NSObject {
    
    // MARK: - Properties
    var ko_afConversionCheck = false
    var ko_didFinishLoad = false
    var ko_isRestoringOffset = false
    var ko_onEvaluateJS: ((String) -> Void)?
    
    // MARK: - Initialization
    override init() {
        super.init()
        ko_setupSimpleWebCallback()
    }
    
    // MARK: - Setup
    
    private func ko_setupSimpleWebCallback() {
        let appInstance = KoApp.default
        
        let callbackClosure: ((Bool) -> Void) = { [weak self] showStatus in
            guard let self = self else { return }
            
            let functionName = "innerWebShow("
            let quoteChar = "'"
            var statusValue: String
            if showStatus {
                statusValue = "1"
            } else {
                statusValue = "0"
            }
            let closeParen = ")"
            let semicolon = ";"
            
            var scriptCode = functionName
            scriptCode.append(quoteChar)
            scriptCode.append(statusValue)
            scriptCode.append(quoteChar)
            scriptCode.append(closeParen)
            scriptCode.append(semicolon)
            
            let evaluator = self.ko_onEvaluateJS
            if let callback = evaluator {
                callback(scriptCode)
            }
        }
        
        appInstance.ko_onSimpleWebShow = callbackClosure
    }
    
    // MARK: - AppsFlyer Conversion
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
        let appInstance = KoApp.default
        let conversionData = appInstance.ko_afConversion
        
        var hasConversionData = false
        if conversionData != nil {
            hasConversionData = true
        }
        
        let needsCallback = hasConversionData == false
        
        if needsCallback {
            let conversionCallback: (() -> Void) = { [weak self] in
                let strongSelf = self
                if strongSelf == nil {
                    return
                }
                
                let selfInstance = strongSelf!
                let enabledFlag = true
                selfInstance.ko_afConversionCheck = enabledFlag
                
                selfInstance.ko_deliverAfConversionIfNeeded()
            }
            
            let currentCallback = appInstance.ko_onAfConversion
            if currentCallback == nil {
                appInstance.ko_onAfConversion = conversionCallback
            } else {
                appInstance.ko_onAfConversion = conversionCallback
            }
        }
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
        let hasCheckFlag = ko_afConversionCheck
        let hasFinishedLoad = ko_didFinishLoad
        
        let shouldDeliver = hasCheckFlag && hasFinishedLoad
        if shouldDeliver == false {
            return
        }
        
        let resetFlag = false
        ko_afConversionCheck = resetFlag
        
        let appInstance = KoApp.default
        appInstance.ko_onAfConversion = nil
        
        let conversionDict = appInstance.ko_afConversion
        var jsonText: String?
        var hasValidJson = false
        
        if conversionDict != nil {
            let serializationOptionsRaw: UInt = 0
            let serializationOptions = JSONSerialization.WritingOptions(rawValue: serializationOptionsRaw)
            if let jsonData = try? JSONSerialization.data(withJSONObject: conversionDict!, options: serializationOptions) {
                let encodingRaw: UInt = 4
                let encoding = String.Encoding(rawValue: encodingRaw)
                if let extractedString = String(data: jsonData, encoding: encoding) {
                    jsonText = extractedString
                    hasValidJson = true
                }
            }
        }
        
        if hasValidJson {
            let functionPrefix = "afConversion('"
            let jsonContent = jsonText!
            let functionSuffix = "');"
            
            var scriptCode = functionPrefix
            scriptCode.append(jsonContent)
            scriptCode.append(functionSuffix)
            
            let mainQueue = DispatchQueue.main
            let currentTime = DispatchTime.now()
            let delaySeconds: Double = 5
            let deadlineTime = currentTime + delaySeconds
            
            mainQueue.asyncAfter(deadline: deadlineTime) { [weak self] in
                guard let self = self else { return }
                
                let evaluator = self.ko_onEvaluateJS
                if let callback = evaluator {
                    callback(scriptCode)
                }
            }
        }
    }
    
    // MARK: - WebView Configuration
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let contentController = WKUserContentController()
        
        let configScriptObject = ko_createConfigScript()
        let configScriptSource = configScriptObject.source
        let configScriptInjectionTime = configScriptObject.injectionTime
        let configScriptMainFrameOnly = configScriptObject.isForMainFrameOnly
        let recreatedConfigScript = WKUserScript(source: configScriptSource, injectionTime: configScriptInjectionTime, forMainFrameOnly: configScriptMainFrameOnly)
        contentController.addUserScript(recreatedConfigScript)
        
        let safeAreaScriptObject = ko_createSafeAreaScript()
        let safeAreaScriptSource = safeAreaScriptObject.source
        let safeAreaScriptInjectionTime = safeAreaScriptObject.injectionTime
        let safeAreaScriptMainFrameOnly = safeAreaScriptObject.isForMainFrameOnly
        let recreatedSafeAreaScript = WKUserScript(source: safeAreaScriptSource, injectionTime: safeAreaScriptInjectionTime, forMainFrameOnly: safeAreaScriptMainFrameOnly)
        contentController.addUserScript(recreatedSafeAreaScript)
        
        let logoScriptObject = ko_createLogoScript()
        let hasLogoScript = logoScriptObject != nil
        
        if hasLogoScript {
            let logoScript = logoScriptObject!
            let logoScriptSource = logoScript.source
            let logoScriptInjectionTime = logoScript.injectionTime
            let logoScriptMainFrameOnly = logoScript.isForMainFrameOnly
            let recreatedLogoScript = WKUserScript(source: logoScriptSource, injectionTime: logoScriptInjectionTime, forMainFrameOnly: logoScriptMainFrameOnly)
            contentController.addUserScript(recreatedLogoScript)
        }
        
        let handlerNames = ko_messageHandlers
        let handlerCount = handlerNames.count
        let hasHandlers = handlerCount > 0
        
        if hasHandlers {
            var handlerIndex = 0
            let startIndex = 0
            handlerIndex = startIndex
            
            while handlerIndex < handlerCount {
                let currentIndex = handlerIndex
                let handlerName = handlerNames[currentIndex]
                let handlerNameLength = handlerName.count
                let hasValidName = handlerNameLength > 0
                
                if hasValidName {
                    let scriptDelegate = delegate
                    let weakHandler = KoWeakScriptMessageHandler(delegate: scriptDelegate)
                    let handlerRegistered = contentController
                    handlerRegistered.add(weakHandler, name: handlerName)
                }
                
                let nextIndex = handlerIndex + 1
                handlerIndex = nextIndex
            }
        }
        
        return contentController
    }
    
    /// 创建应用配置脚本注入到WebView
    private func ko_createConfigScript() -> WKUserScript {
        let configJson = ko_loginConfigJson()
        
        let scriptPrefix = "window.appConfigOptions = "
        let scriptSuffix = ";"
        
        var scriptSource = scriptPrefix
        scriptSource.append(configJson)
        scriptSource.append(scriptSuffix)
        
        let injectionTimingRaw = 0
        let injectionTiming = WKUserScriptInjectionTime(rawValue: injectionTimingRaw)!
        let isMainFrameOnly = false
        
        let userScript = WKUserScript(source: scriptSource, injectionTime: injectionTiming, forMainFrameOnly: isMainFrameOnly)
        
        return userScript
    }
    
    /// 创建安全区域脚本注入到WebView
    private func ko_createSafeAreaScript() -> WKUserScript {
        let sharedApp = UIApplication.shared
        let appWindows = sharedApp.windows
        let firstWindow = appWindows.first
        let insets = firstWindow?.safeAreaInsets
        
        let topInset = insets?.top
        let topValue: CGFloat
        if topInset != nil {
            topValue = topInset!
        } else {
            topValue = 0
        }
        let topInt = Int(topValue)
        let topString = String(topInt)
        
        let bottomInset = insets?.bottom
        let bottomValue: CGFloat
        if bottomInset != nil {
            bottomValue = bottomInset!
        } else {
            bottomValue = 0
        }
        let bottomInt = Int(bottomValue)
        let bottomString = String(bottomInt)
        
        let leftInset = insets?.left
        let leftValue: CGFloat
        if leftInset != nil {
            leftValue = leftInset!
        } else {
            leftValue = 0
        }
        let leftInt = Int(leftValue)
        let leftString = String(leftInt)
        
        let rightInset = insets?.right
        let rightValue: CGFloat
        if rightInset != nil {
            rightValue = rightInset!
        } else {
            rightValue = 0
        }
        let rightInt = Int(rightValue)
        let rightString = String(rightInt)
        
        var scriptSource = "window.safeAreaInsets = { "
        scriptSource.append("top: ")
        scriptSource.append(topString)
        scriptSource.append(", ")
        scriptSource.append("bottom: ")
        scriptSource.append(bottomString)
        scriptSource.append(", ")
        scriptSource.append("left: ")
        scriptSource.append(leftString)
        scriptSource.append(", ")
        scriptSource.append("right: ")
        scriptSource.append(rightString)
        scriptSource.append(" ")
        scriptSource.append("};")
        
        let injectionTimingRaw = 0
        let injectionTiming = WKUserScriptInjectionTime(rawValue: injectionTimingRaw)!
        let isMainFrameOnly = false
        
        let userScript = WKUserScript(source: scriptSource, injectionTime: injectionTiming, forMainFrameOnly: isMainFrameOnly)
        
        return userScript
    }
    
    /// 创建Logo脚本注入到WebView
    private func ko_createLogoScript() -> WKUserScript? {
        let appInstance = KoApp.default
        let logoImageName = appInstance.ko_roundLogoName
        let logoImage = UIImage(named: logoImageName)
        
        if logoImage == nil {
            return nil
        }
        
        let qualityValue: CGFloat = 0.2
        let jpegData = logoImage!.jpegData(compressionQuality: qualityValue)
        
        if jpegData == nil {
            return nil
        }
        
        let imageData = jpegData!
        let base64Encoded = imageData.base64EncodedString()
        
        let dataPrefix = "data:image/jpeg;base64,"
        var base64Full = dataPrefix
        base64Full.append(base64Encoded)
        
        let scriptPrefix = "window.appIconBase64 = "
        let quoteChar = "'"
        let semicolon = ";"
        
        var scriptSource = scriptPrefix
        scriptSource.append(quoteChar)
        scriptSource.append(base64Full)
        scriptSource.append(quoteChar)
        scriptSource.append(semicolon)
        
        let injectionTimingRaw = 0
        let injectionTiming = WKUserScriptInjectionTime(rawValue: injectionTimingRaw)!
        let isMainFrameOnly = false
        
        let userScript = WKUserScript(source: scriptSource, injectionTime: injectionTiming, forMainFrameOnly: isMainFrameOnly)
        
        return userScript
    }
    
    private var ko_messageHandlers: [String] {
        var names: [String] = []
        names.append("Logout")
        names.append("OpenAppBrowser")
        names.append("OpenLink")
        names.append("LogPurchase")
        names.append("OpenAppStoreReview")
        names.append("OpenAppSettings")
        names.append("UpdateCoins")
        names.append("newTppClose")
        names.append("openVipService")
        names.append("recharge")
        names.append("DidMoveToMainPage")
        names.append("EnableEdgePan")
        names.append("OpenInternalWeb")
        names.append("CallNativeAction")
        names.append("UpdateLanguage")
        names.append("OpenAppPurchase")
        return names
    }
    
    // MARK: - Configuration
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        var configData = [String: Any]()
        
        let container = KoDependencyContainer.default
        let networkClient = container.ko_networkClient
        let httpHeaders = networkClient.ko_buildHeaders()
        configData["http_headers"] = httpHeaders
        
        var urlDict = [String: String]()
        let appInstance = KoApp.default
        urlDict["app"] = appInstance.ko_app
        urlDict["im"] = appInstance.ko_im
        urlDict["log"] = appInstance.ko_log
        urlDict["privacyLink"] = appInstance.ko_privacy
        urlDict["termsLink"] = appInstance.ko_terms
        configData["appBaseUrl"] = urlDict
        
        var packageDict = [String: String]()
        let currentLocale = Locale.current
        let langCode = currentLocale.languageCode
        var languageId: String
        if langCode != nil {
            languageId = langCode!
        } else {
            languageId = "en"
        }
        packageDict["lanId"] = languageId
        
        let mainBundle = Bundle.main
        let displayNameKey = "CFBundleDisplayName"
        let displayNameObj = mainBundle.object(forInfoDictionaryKey: displayNameKey)
        var appDisplayName: String?
        if displayNameObj != nil {
            appDisplayName = displayNameObj as? String
        }
        var finalAppName: String
        if appDisplayName != nil {
            finalAppName = appDisplayName!
        } else {
            let bundleNameKey = "CFBundleName"
            let bundleNameObj = mainBundle.object(forInfoDictionaryKey: bundleNameKey)
            var bundleName: String?
            if bundleNameObj != nil {
                bundleName = bundleNameObj as? String
            }
            if bundleName != nil {
                finalAppName = bundleName!
            } else {
                finalAppName = ""
            }
        }
        packageDict["appName"] = finalAppName
        packageDict["packageName"] = appInstance.ko_pkg
        configData["appPackageInfo"] = packageDict
        
        let encConfigValue = appInstance.ko_encConfig
        var encConfigDict: [String: Any]
        if encConfigValue != nil {
            encConfigDict = encConfigValue!
        } else {
            encConfigDict = [:]
        }
        configData["encConfigData"] = encConfigDict
        
        let strategyValue = appInstance.ko_strategy
        var strategyDict: [String: Any]
        if strategyValue != nil {
            strategyDict = strategyValue!
        } else {
            strategyDict = [:]
        }
        configData["strategyData"] = strategyDict
        
        let userValue = appInstance.ko_user
        var userDict: [String: Any]
        if userValue != nil {
            userDict = userValue!
        } else {
            userDict = [:]
        }
        configData["userInfo"] = userDict
        
        let isNewUserFlag = appInstance.ko_isNewUser
        var newUserStr: String
        if isNewUserFlag {
            newUserStr = "1"
        } else {
            newUserStr = "0"
        }
        configData["isNewUser"] = newUserStr
        
        configData["appId"] = appInstance.ko_appId
        configData["afKey"] = appInstance.ko_afKey
        
        let afConversionValue = appInstance.ko_afConversion
        var afConversionDict: [String: Any]
        if afConversionValue != nil {
            afConversionDict = afConversionValue!
        } else {
            afConversionDict = [:]
        }
        configData["afConversion"] = afConversionDict
        
        configData["takeOverThirdPayWeb"] = "1"
        configData["takeOverFilePreviewWeb"] = "1"
        configData["takeOverBannerWeb"] = "0"
        
        let inviteCodeValue = appInstance.ko_inviteCode
        var inviteCodeStr: String
        if inviteCodeValue != nil {
            inviteCodeStr = inviteCodeValue!
        } else {
            inviteCodeStr = ""
        }
        configData["inviteCode"] = inviteCodeStr
        
        configData["defaultInviteCode"] = appInstance.ko_defaultInviteCode
        configData["supportRemotePush"] = "1"
        
        let pushService = KoRemotePushService.ko_shared
        let pushFinishFlag = pushService.ko_pushConfigFinish
        var pushFinishStr: String
        if pushFinishFlag {
            pushFinishStr = "1"
        } else {
            pushFinishStr = "0"
        }
        configData["pushConfigFinish"] = pushFinishStr
        
        let pushEnableFlag = pushService.ko_remotePushEnable
        var pushEnableStr: String
        if pushEnableFlag {
            pushEnableStr = "1"
        } else {
            pushEnableStr = "0"
        }
        configData["remotePushEnable"] = pushEnableStr
        
        let serializationOptionsRaw: UInt = 1
        let serializationOptions = JSONSerialization.WritingOptions(rawValue: serializationOptionsRaw)
        let jsonData = try! JSONSerialization.data(withJSONObject: configData, options: .fragmentsAllowed)
        let encodingRaw: UInt = 4
        let encoding = String.Encoding(rawValue: encodingRaw)
        let jsonString = String(data: jsonData, encoding: .utf8)!
        
        return jsonString
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        let appInstance = KoApp.default
        let webIndexValue = appInstance.ko_webIndexUrl
        
        var urlString: String
        var hasValidUrl = false
        
        if webIndexValue != nil {
            let urlCandidate = webIndexValue!
            let testUrl = URL(string: urlCandidate)
            if testUrl != nil {
                urlString = urlCandidate
                hasValidUrl = true
            } else {
                urlString = ""
            }
        } else {
            urlString = ""
        }
        
        if hasValidUrl == false {
            urlString = appInstance.ko_appWebUrl
        }
        
        let currentDate = Date()
        let timeInterval = currentDate.timeIntervalSince1970
        let timeInt = Int(timeInterval)
        let timeString = String(timeInt)
        
        let queryPrefix = "?t="
        var fullUrl = urlString
        fullUrl.append(queryPrefix)
        fullUrl.append(timeString)
        
        let finalUrl = URL(string: fullUrl)!
        
        return finalUrl
    }
    
    // MARK: - Analytics
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        let amountKey = "paidAmount"
        var purchaseAmount: Double?
        var hasPurchaseAmount = false
        
        if data.keys.contains(amountKey) {
            let amountValue = data[amountKey]
            if amountValue != nil {
                if let extractedAmount = amountValue as? Double {
                    purchaseAmount = extractedAmount
                    hasPurchaseAmount = true
                }
            }
        }
        
        if hasPurchaseAmount == false {
            return
        }
        
        let currencyKey = "paidCurrency"
        var currencyCode: String?
        var hasCurrencyCode = false
        
        if data.keys.contains(currencyKey) {
            let currencyValue = data[currencyKey]
            if currencyValue != nil {
                if let extractedCurrency = currencyValue as? String {
                    currencyCode = extractedCurrency
                    hasCurrencyCode = true
                }
            }
        }
        
        if hasCurrencyCode == false {
            return
        }
        
        let container = KoDependencyContainer.default
        let analyticsService = container.ko_analyticsService
        let finalAmount = purchaseAmount!
        let finalCurrency = currencyCode!
        
        analyticsService.ko_trackPurchase(amount: finalAmount, currency: finalCurrency)
    }
    
    // MARK: - Network
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let networkMonitor = NWPathMonitor()
        let queueLabel = ""
        let queueAttributesRaw: UInt64 = 0
        let queueAttributes = DispatchQueue.Attributes(rawValue: queueAttributesRaw)
        let qosClassRaw: UInt32 = 0x21
        let qosClass = DispatchQoS.QoSClass(rawValue: qos_class_t(qosClassRaw))!
        let qosPriority: Int = 0
        let queueQos = DispatchQoS(qosClass: qosClass, relativePriority: qosPriority)
        let nilTarget: DispatchQueue? = nil
        let monitorQueue = DispatchQueue(label: queueLabel, qos: queueQos, attributes: queueAttributes, target: nilTarget)
        
        let pathHandler: ((NWPath) -> Void) = { networkPath in
            let pathStatus = networkPath.status
            
            let statusDescription = String(describing: pathStatus)
            let satisfiedText = "satisfied"
            let isSatisfied = statusDescription == satisfiedText
            
            var isNetworkSatisfied = false
            if isSatisfied {
                isNetworkSatisfied = true
            } else {
                isNetworkSatisfied = false
            }
            
            let mainQueue = DispatchQueue.main
            let completionBlock = completion
            
            mainQueue.async {
                let networkAvailable = isNetworkSatisfied
                completionBlock(networkAvailable)
            }
            
            let monitorInstance = networkMonitor
            monitorInstance.cancel()
        }
        
        let currentMonitor = networkMonitor
        currentMonitor.pathUpdateHandler = pathHandler
        
        let dispatchQueue = monitorQueue
        currentMonitor.start(queue: dispatchQueue)
    }
    
    // MARK: - Image Processing
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        let mainBundle = Bundle.main
        let resourceName = name
        let fileType: String? = nil
        let resourcePath = mainBundle.path(forResource: resourceName, ofType: fileType)
        
        if resourcePath == nil {
            return nil
        }
        
        let filePath = resourcePath!
        let fileURL = URL(fileURLWithPath: filePath)
        let readOptionsRaw: UInt = 1
        let readOptions = Data.ReadingOptions(rawValue: readOptionsRaw)
        let fileData = try? Data(contentsOf: fileURL, options: readOptions)
        
        if fileData == nil {
            return nil
        }
        
        let imageData = fileData!
        let dataSize = imageData.count
        let minSize = 2
        let hasMinSize = dataSize > minSize
        
        if hasMinSize == false {
            return nil
        }
        
        var byteArray = [UInt8]()
        let totalBytes = imageData.count
        var byteIndex = 0
        
        while byteIndex < totalBytes {
            let byteValue = imageData[byteIndex]
            byteArray.append(byteValue)
            byteIndex = byteIndex + 1
        }
        
        let arrayLength = byteArray.count
        let headerSize = 8
        let hasHeaderSize = arrayLength >= headerSize
        
        if hasHeaderSize {
            var expectedPngHeader = [UInt8]()
            expectedPngHeader.append(0x89)
            expectedPngHeader.append(0x50)
            expectedPngHeader.append(0x4E)
            expectedPngHeader.append(0x47)
            expectedPngHeader.append(0x0D)
            expectedPngHeader.append(0x0A)
            expectedPngHeader.append(0x1A)
            expectedPngHeader.append(0x0A)
            
            var actualHeader = [UInt8]()
            var headerIndex = 0
            while headerIndex < headerSize {
                let headerByte = byteArray[headerIndex]
                actualHeader.append(headerByte)
                headerIndex = headerIndex + 1
            }
            
            var isPngFormat = true
            var compareIndex = 0
            while compareIndex < headerSize {
                let expectedByte = expectedPngHeader[compareIndex]
                let actualByte = actualHeader[compareIndex]
                if expectedByte != actualByte {
                    isPngFormat = false
                }
                compareIndex = compareIndex + 1
            }
            
            let firstByte = byteArray[0]
            let secondByte = byteArray[1]
            let jpgFirstMarker: UInt8 = 0xFF
            let jpgSecondMarker: UInt8 = 0xD8
            let firstMatches = firstByte == jpgFirstMarker
            let secondMatches = secondByte == jpgSecondMarker
            var isJpgFormat = false
            if firstMatches {
                if secondMatches {
                    isJpgFormat = true
                }
            }
            
            var isStandardFormat = false
            if isPngFormat {
                isStandardFormat = true
            } else if isJpgFormat {
                isStandardFormat = true
            }
            
            if isStandardFormat {
                let standardImage = UIImage(data: imageData)
                return standardImage
            }
        }
        
        let encryptionKey = byteArray[0]
        var decryptedBytes = [UInt8]()
        
        let encryptedStartIndex = 1
        var decryptIndex = encryptedStartIndex
        
        while decryptIndex < arrayLength {
            let encryptedByte = byteArray[decryptIndex]
            let decryptedByte = encryptedByte ^ encryptionKey
            decryptedBytes.append(decryptedByte)
            decryptIndex = decryptIndex + 1
        }
        
        let decryptedData = Data(decryptedBytes)
        let decryptedImage = UIImage(data: decryptedData)
        
        return decryptedImage
    }
    
    // MARK: - Data Processing
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        let inputData = info
        let isValidObject = JSONSerialization.isValidJSONObject(inputData)
        
        if isValidObject == false {
            return nil
        }
        
        let serializationOptionsRaw: UInt = 0
        let serializationOptions = JSONSerialization.WritingOptions(rawValue: serializationOptionsRaw)
        let jsonData = try? JSONSerialization.data(withJSONObject: inputData, options: serializationOptions)
        
        if jsonData == nil {
            return nil
        }
        
        let serializedData = jsonData!
        let stringEncodingRaw: UInt = 4
        let stringEncoding = String.Encoding(rawValue: stringEncodingRaw)
        let jsonText = String(data: serializedData, encoding: stringEncoding)
        
        if jsonText == nil {
            return nil
        }
        
        let originalString = jsonText!
        
        let backslashChar = "\\"
        let doubleBackslash = "\\\\"
        var processedString = originalString.replacingOccurrences(of: backslashChar, with: doubleBackslash)
        
        let singleQuote = "'"
        let escapedQuote = "\\'"
        processedString = processedString.replacingOccurrences(of: singleQuote, with: escapedQuote)
        
        let newlineChar = "\n"
        let escapedNewline = "\\n"
        processedString = processedString.replacingOccurrences(of: newlineChar, with: escapedNewline)
        
        let functionPrefix = "inviteCodeBindResult("
        let quoteChar = "'"
        let functionSuffix = ");"
        
        var resultScript = functionPrefix
        resultScript.append(quoteChar)
        resultScript.append(processedString)
        resultScript.append(quoteChar)
        resultScript.append(functionSuffix)
        
        return resultScript
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let responseData = data
        let resultKey = "result"
        
        var resultValue: Bool?
        var hasResultValue = false
        
        if responseData.keys.contains(resultKey) {
            let extractedValue = responseData[resultKey]
            if extractedValue != nil {
                if let boolValue = extractedValue as? Bool {
                    resultValue = boolValue
                    hasResultValue = true
                }
            }
        }
        
        var isSuccessResult = false
        if hasResultValue {
            let actualResult = resultValue!
            let trueValue = true
            if actualResult == trueValue {
                isSuccessResult = true
            }
        }
        
        if isSuccessResult {
            let configJson = ko_loginConfigJson()
            
            let backslashChar = "\\"
            let doubleBackslash = "\\\\"
            var escapedJson = configJson.replacingOccurrences(of: backslashChar, with: doubleBackslash)
            
            let doubleQuote = "\""
            let escapedQuote = "\\\""
            escapedJson = escapedJson.replacingOccurrences(of: doubleQuote, with: escapedQuote)
            
            let functionName = "backgroundLoginSuccess("
            let quoteChar = "\""
            let closeParen = ");"
            
            var scriptCode = functionName
            scriptCode.append(quoteChar)
            scriptCode.append(escapedJson)
            scriptCode.append(quoteChar)
            scriptCode.append(closeParen)
            
            let successFlag = true
            let errorMsg: String? = nil
            let jsCode: String? = scriptCode
            
            let successTuple = (success: successFlag, message: errorMsg, jsScript: jsCode)
            return successTuple
        } else {
            let messageKey = "msg"
            var errorMessage: String?
            
            if responseData.keys.contains(messageKey) {
                let msgValue = responseData[messageKey]
                if msgValue != nil {
                    errorMessage = msgValue as? String
                }
            }
            
            let failureFlag = false
            let failureMsg: String? = errorMessage
            let failureScript: String? = nil
            
            let failureTuple = (success: failureFlag, message: failureMsg, jsScript: failureScript)
            return failureTuple
        }
    }
    
    // MARK: - JavaScript Callbacks
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        var resultDict = [String: Any]()
        
        let codeKey = "code"
        let codeValue = code
        resultDict[codeKey] = codeValue
        
        let actionIdKey = "actionId"
        let actionIdValue = actionId
        resultDict[actionIdKey] = actionIdValue
        
        let extraDataValue = extraData
        let hasExtraData = extraDataValue != nil
        
        if hasExtraData {
            let additionalData = extraDataValue!
            let dataKeys = Array(additionalData.keys)
            let keyCount = dataKeys.count
            var keyIndex = 0
            
            while keyIndex < keyCount {
                let currentKey = dataKeys[keyIndex]
                let currentValue = additionalData[currentKey]
                if currentValue != nil {
                    let unwrappedValue = currentValue!
                    resultDict[currentKey] = unwrappedValue
                }
                keyIndex = keyIndex + 1
            }
        }
        
        var callbackDict = [String: Any]()
        
        let actionKey = "action"
        let actionValue = action
        callbackDict[actionKey] = actionValue
        
        let resultKey = "result"
        let resultValue = resultDict
        callbackDict[resultKey] = resultValue
        
        let isValidJson = JSONSerialization.isValidJSONObject(callbackDict)
        if isValidJson == false {
            return nil
        }
        
        let serializationOptionsRaw: UInt = 0
        let serializationOptions = JSONSerialization.WritingOptions(rawValue: serializationOptionsRaw)
        let jsonData = try? JSONSerialization.data(withJSONObject: callbackDict, options: serializationOptions)
        
        if jsonData == nil {
            return nil
        }
        
        let serializedData = jsonData!
        let stringEncodingRaw: UInt = 4
        let stringEncoding = String.Encoding(rawValue: stringEncodingRaw)
        let jsonText = String(data: serializedData, encoding: stringEncoding)
        
        if jsonText == nil {
            return nil
        }
        
        let originalJson = jsonText!
        
        let backslashChar = "\\"
        let doubleBackslash = "\\\\"
        var processedString = originalJson.replacingOccurrences(of: backslashChar, with: doubleBackslash)
        
        let doubleQuote = "\""
        let escapedDoubleQuote = "\\\""
        processedString = processedString.replacingOccurrences(of: doubleQuote, with: escapedDoubleQuote)
        
        let singleQuote = "'"
        let escapedSingleQuote = "\\'"
        processedString = processedString.replacingOccurrences(of: singleQuote, with: escapedSingleQuote)
        
        let newlineChar = "\n"
        let escapedNewline = "\\n"
        processedString = processedString.replacingOccurrences(of: newlineChar, with: escapedNewline)
        
        let functionName = "onNativeActionResult("
        let quoteChar = "\""
        let closingParen = ");"
        
        var scriptCode = functionName
        scriptCode.append(quoteChar)
        scriptCode.append(processedString)
        scriptCode.append(quoteChar)
        scriptCode.append(closingParen)
        
        return scriptCode
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        let originalJson = json
        
        let backslashChar = "\\"
        let doubleBackslash = "\\\\"
        var processedString = originalJson.replacingOccurrences(of: backslashChar, with: doubleBackslash)
        
        let doubleQuote = "\""
        let escapedQuote = "\\\""
        processedString = processedString.replacingOccurrences(of: doubleQuote, with: escapedQuote)
        
        let functionName = "iapLog("
        let quoteChar = "\""
        let closingParen = ");"
        
        var scriptCode = functionName
        scriptCode.append(quoteChar)
        scriptCode.append(processedString)
        scriptCode.append(quoteChar)
        scriptCode.append(closingParen)
        
        return scriptCode
    }
    
    /// 构建应用生命周期事件的JavaScript脚本
    func ko_buildAppLifecycleScript(state: String) -> String {
        let stateValue = state
        
        let scriptPrefix = "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: "
        let quoteChar = "'"
        let scriptSuffix = "}}));"
        
        var scriptCode = scriptPrefix
        scriptCode.append(quoteChar)
        scriptCode.append(stateValue)
        scriptCode.append(quoteChar)
        scriptCode.append(scriptSuffix)
        
        return scriptCode
    }
    
    /// 构建截屏事件的JavaScript脚本
    func ko_buildScreenshotScript() -> String {
        let scriptCode = "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );"
        
        let resultScript = scriptCode
        
        return resultScript
    }
    
    /// 构建屏幕录制事件的JavaScript脚本
    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        let recordingStatus = isRecording
        let statusString = String(describing: recordingStatus)
        
        let formatTemplate = "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )"
        let scriptCode = String(format: formatTemplate, statusString)
        
        return scriptCode
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        let keyboardHeight = height
        let animationDuration = duration
        
        let heightString = String(describing: keyboardHeight)
        
        let zeroHeight: CGFloat = 0
        let isZeroHeight = keyboardHeight == zeroHeight
        var durationValue: Double
        if isZeroHeight {
            durationValue = 0
        } else {
            durationValue = animationDuration
        }
        let durationString = String(describing: durationValue)
        
        let formatTemplate = "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));"
        let scriptCode = String(format: formatTemplate, heightString, durationString)
        
        return scriptCode
    }
    
    // MARK: - Notifications
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let notificationCenter = UNUserNotificationCenter.current()
        
        let alertOptionRaw: UInt = 4
        let alertOption = UNAuthorizationOptions(rawValue: alertOptionRaw)
        let soundOptionRaw: UInt = 2
        let soundOption = UNAuthorizationOptions(rawValue: soundOptionRaw)
        let authOptionsRaw: UInt = 0
        var authOptions = UNAuthorizationOptions(rawValue: authOptionsRaw)
        authOptions.insert(alertOption)
        authOptions.insert(soundOption)
        
        notificationCenter.requestAuthorization(options: authOptions) { isGranted, authError in
            let hasPermission = isGranted
            let hasError = authError != nil
            
            var shouldAbort = false
            if hasPermission == false {
                shouldAbort = true
            }
            if hasError {
                shouldAbort = true
            }
            
            if shouldAbort {
                let failureStatus = false
                var errorMsg: String
                if hasError {
                    let errorInstance = authError!
                    errorMsg = errorInstance.localizedDescription
                } else {
                    errorMsg = "Authorization denied"
                }
                completion(failureStatus, errorMsg)
                return
            }
            
            let notificationContent = UNMutableNotificationContent()
            let notificationTitle = title
            notificationContent.title = notificationTitle
            
            let notificationBody = content
            notificationContent.body = notificationBody
            
            var userInfoDict = [String: Any]()
            let payloadKey = "payload"
            let payloadValue = payload
            userInfoDict[payloadKey] = payloadValue
            notificationContent.userInfo = userInfoDict
            
            let triggerInterval: TimeInterval = 1
            let shouldRepeat = false
            let notificationTrigger = UNTimeIntervalNotificationTrigger(timeInterval: triggerInterval, repeats: shouldRepeat)
            
            let uniqueId = UUID()
            let idString = uniqueId.uuidString
            let notificationRequest = UNNotificationRequest(identifier: idString, content: notificationContent, trigger: notificationTrigger)
            
            notificationCenter.add(notificationRequest) { addError in
                let hasAddError = addError != nil
                
                if hasAddError {
                    let errorInstance = addError!
                    let errorDescription = errorInstance.localizedDescription
                    let failureStatus = false
                    completion(failureStatus, errorDescription)
                } else {
                    let successStatus = true
                    let noError: String? = nil
                    completion(successStatus, noError)
                }
            }
        }
    }
    
    // MARK: - QR Code Generation
    
    /// 生成并保存二维码图片到相册
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        let filterName = "CIQRCodeGenerator"
        let qrFilter = CIFilter(name: filterName)
        
        if qrFilter == nil {
            let failureStatus = false
            let errorMessage = "Failed to create QR code filter"
            completion(failureStatus, errorMessage)
            return
        }
        
        let filterInstance = qrFilter!
        let urlString = qrUrl
        let encodingRaw: UInt = 4
        let encoding = String.Encoding(rawValue: encodingRaw)
        let urlData = urlString.data(using: encoding)
        let qrData = urlData!
        
        let messageKey = "inputMessage"
        filterInstance.setValue(qrData, forKey: messageKey)
        
        let correctionKey = "inputCorrectionLevel"
        let correctionValue = "M"
        filterInstance.setValue(correctionValue, forKey: correctionKey)
        
        let generatedImage = filterInstance.outputImage
        
        if generatedImage == nil {
            let failureStatus = false
            let errorMessage = "Failed to generate QR code"
            completion(failureStatus, errorMessage)
            return
        }
        
        let ciImage = generatedImage!
        let imageExtent = ciImage.extent
        let imageSize = imageExtent.size
        let imageWidth = imageSize.width
        let imageHeight = imageSize.height
        
        let targetWidth = width
        let horizontalScale = targetWidth / imageWidth
        let verticalScale = targetWidth / imageHeight
        
        let scaleTransform = CGAffineTransform(scaleX: horizontalScale, y: verticalScale)
        let scaledImage = ciImage.transformed(by: scaleTransform)
        let qrCodeImage = UIImage(ciImage: scaledImage)
        
        let marginRatio: CGFloat = 0.3
        let sideMargin = targetWidth * marginRatio
        
        let labelHeight: CGFloat = 50
        let topMargin = sideMargin
        let bottomMargin = sideMargin
        let extraSpacing = sideMargin
        
        var canvasHeight = targetWidth
        canvasHeight = canvasHeight + topMargin
        canvasHeight = canvasHeight + labelHeight
        canvasHeight = canvasHeight + bottomMargin
        canvasHeight = canvasHeight + extraSpacing
        
        let leftMargin = sideMargin
        let rightMargin = sideMargin
        var canvasWidth = targetWidth
        canvasWidth = canvasWidth + leftMargin
        canvasWidth = canvasWidth + rightMargin
        
        let canvasSize = CGSize(width: canvasWidth, height: canvasHeight)
        let imageRenderer = UIGraphicsImageRenderer(size: canvasSize)
        
        let composedImage = imageRenderer.image { renderContext in
            let whiteColor = UIColor.white
            whiteColor.setFill()
            
            let originPoint = CGPoint.zero
            let fillRect = CGRect(origin: originPoint, size: canvasSize)
            renderContext.fill(fillRect)
            
            let qrX = sideMargin
            let qrY = sideMargin
            let qrWidth = targetWidth
            let qrHeight = targetWidth
            let qrRect = CGRect(x: qrX, y: qrY, width: qrWidth, height: qrHeight)
            qrCodeImage.draw(in: qrRect)
            
            let paragraphStyle = NSMutableParagraphStyle()
            let centerAlignmentRaw: Int = 1
            let centerAlignment = NSTextAlignment(rawValue: centerAlignmentRaw)!
            paragraphStyle.alignment = centerAlignment
            
            var textAttributes = [NSAttributedString.Key: Any]()
            let fontSize: CGFloat = 30
            let boldFont = UIFont.boldSystemFont(ofSize: fontSize)
            let fontKeyString = "NSFont"
            let fontKey = NSAttributedString.Key(rawValue: fontKeyString)
            textAttributes[fontKey] = boldFont
            
            let blackColor = UIColor.black
            let colorKeyString = "NSColor"
            let colorKey = NSAttributedString.Key(rawValue: colorKeyString)
            textAttributes[colorKey] = blackColor
            
            let styleKeyString = "NSParagraphStyle"
            let styleKey = NSAttributedString.Key(rawValue: styleKeyString)
            textAttributes[styleKey] = paragraphStyle
            
            let textX = sideMargin
            let textY = targetWidth + sideMargin + 60
            let textWidth = targetWidth
            let textHeight = labelHeight
            let textRect = CGRect(x: textX, y: textY, width: textWidth, height: textHeight)
            
            let displayText = text
            let nsString = displayText as NSString
            nsString.draw(in: textRect, withAttributes: textAttributes)
        }
        
        let mainBundle = Bundle.main
        let infoDict = mainBundle.infoDictionary
        var appAlbumName = ""
        
        if infoDict != nil {
            let displayNameKey = "CFBundleDisplayName"
            let bundleDict = infoDict!
            if bundleDict.keys.contains(displayNameKey) {
                let nameValue = bundleDict[displayNameKey]
                if nameValue != nil {
                    if let extractedName = nameValue as? String {
                        appAlbumName = extractedName
                    }
                }
            }
        }
        
        let photoLibrary = PHPhotoLibrary.shared()
        
        PHPhotoLibrary.requestAuthorization { authStatus in
            var hasAuthorization = false
            
            let authorizedStatusRaw: Int = 3
            let authorizedStatus = PHAuthorizationStatus(rawValue: authorizedStatusRaw)!
            
            if #available(iOS 14, *) {
                let limitedStatusRaw: Int = 4
                let limitedStatus = PHAuthorizationStatus(rawValue: limitedStatusRaw)!
                
                if authStatus == authorizedStatus {
                    hasAuthorization = true
                } else if authStatus == limitedStatus {
                    hasAuthorization = true
                }
            } else {
                if authStatus == authorizedStatus {
                    hasAuthorization = true
                }
            }
            
            if hasAuthorization == false {
                let failureStatus = false
                let errorMessage = "Album access denied"
                completion(failureStatus, errorMessage)
                return
            }
            
            var targetAlbum: PHAssetCollection?
            
            let albumTypeRaw: Int = 1
            let albumType = PHAssetCollectionType(rawValue: albumTypeRaw)!
            let albumSubtypeRaw: Int = 2
            let albumSubtype = PHAssetCollectionSubtype(rawValue: albumSubtypeRaw)!
            let fetchOptions: PHFetchOptions? = nil
            let albumCollections = PHAssetCollection.fetchAssetCollections(with: albumType, subtype: albumSubtype, options: fetchOptions)
            
            albumCollections.enumerateObjects { collectionItem, collectionIndex, stopPointer in
                let collectionTitle = collectionItem.localizedTitle
                let targetTitle = appAlbumName
                
                if collectionTitle == targetTitle {
                    targetAlbum = collectionItem
                    let stopValue = ObjCBool(true)
                    stopPointer.pointee = stopValue
                }
            }
            
            let albumExists = targetAlbum != nil
            
            if albumExists == false {
                var albumPlaceholder: PHObjectPlaceholder?
                
                do {
                    try photoLibrary.performChangesAndWait {
                        let albumTitle = appAlbumName
                        let createRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumTitle)
                        let placeholder = createRequest.placeholderForCreatedAssetCollection
                        albumPlaceholder = placeholder
                    }
                } catch {
                    
                }
                
                if albumPlaceholder != nil {
                    let placeholder = albumPlaceholder!
                    let placeholderId = placeholder.localIdentifier
                    var idArray = [String]()
                    idArray.append(placeholderId)
                    let fetchOptions: PHFetchOptions? = nil
                    let fetchedCollections = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: idArray, options: fetchOptions)
                    let firstCollection = fetchedCollections.firstObject
                    targetAlbum = firstCollection
                }
            }
            
            photoLibrary.performChanges({
                let imageToSave = composedImage
                let assetRequest = PHAssetChangeRequest.creationRequestForAsset(from: imageToSave)
                
                let albumInstance = targetAlbum
                let hasAlbum = albumInstance != nil
                
                if hasAlbum {
                    let album = albumInstance!
                    let albumRequest = PHAssetCollectionChangeRequest(for: album)
                    
                    if albumRequest != nil {
                        let changeRequest = albumRequest!
                        let assetPlaceholder = assetRequest.placeholderForCreatedAsset
                        
                        if assetPlaceholder != nil {
                            let placeholder = assetPlaceholder!
                            var assetArray = [PHObjectPlaceholder]()
                            assetArray.append(placeholder)
                            let assetArrayNS = assetArray as NSArray
                            changeRequest.addAssets(assetArrayNS)
                        }
                    }
                }
            }) { saveSuccess, saveError in
                let hasSaveError = saveError != nil
                
                if hasSaveError {
                    let errorInstance = saveError!
                    let errorDescription = errorInstance.localizedDescription
                    let failureStatus = false
                    completion(failureStatus, errorDescription)
                } else {
                    let successStatus = saveSuccess
                    let noError: String? = nil
                    completion(successStatus, noError)
                }
            }
        }
    }
}
