import Foundation
import CommonCrypto
import DeviceKit
import SVProgressHUD

public class KoResponse {
    init() {}
    public var ko_code: Int?
    public var ko_msg: String?
    public var ko_data: Any?
}

public class KoAPIClient {
    
    /// 构建基础HTTP请求头
    public static func ko_baseHeaders() -> [String: String] {
        let appInfo = KoApp.default
        let currentLocale = Locale.current
        let currentLanguage = currentLocale.languageCode ?? "en"
        let currentRegion = currentLocale.regionCode ?? "en"
        
        let buildBaseHeaders: () -> [String: String] = {
            var result: [String: String] = [:]
            result["device-id"] = appInfo.ko_uuid
            result["model"] = Device.identifier
            result["lang"] = currentLanguage
            result["sys_lan"] = currentLanguage
            result["is_anchor"] = "false"
            result["platform"] = "iOS"
            result["ver"] = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
            result["pkg"] = appInfo.ko_pkg
            result["time_zone"] = TimeZone.current.identifier
            result["device_lang"] = currentLanguage
            result["device_country"] = currentRegion
            result["platform_ver"] = UIDevice.current.systemVersion
            result["system_language"] = currentLocale.identifier
            result["sec_ver"] = "0"
            return result
        }
        
        var headers = buildBaseHeaders()
        
        let hasToken = !appInfo.ko_token.isEmpty
        if hasToken {
            let bearerToken = "Bearer " + appInfo.ko_token
            headers["Authorization"] = bearerToken
            headers["user_id"] = appInfo.ko_userId
        }
        
        let isAfAttribution = appInfo.ko_attribution_sdk == "AF"
        let sdkType = isAfAttribution ? "AF" : "AJ"
        let sdkVersion = isAfAttribution ? (appInfo.ko_afVersion ?? "") : (appInfo.ko_ajVersion ?? "")
        headers["attribution_sdk"] = sdkType
        headers["attribution_sdk_ver"] = sdkVersion
        
        let hasAreaCode = !appInfo.ko_rc_area_code.isEmpty
        if hasAreaCode {
            headers["rc_type"] = appInfo.ko_rc_area_code
        }
        
        return headers
    }
    
    /// 构建风控参数
    public static func ko_riskParameters() -> [String: Any] {
        let appInfo = KoApp.default
        let versionString = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        
        var parameterPairs: [(String, Any)] = []
        parameterPairs.append(("platform", "iOS" as Any))
        parameterPairs.append(("pkg", appInfo.ko_pkg as Any))
        parameterPairs.append(("ver", versionString as Any))
        parameterPairs.append(("platform_ver", UIDevice.current.systemVersion as Any))
        parameterPairs.append(("model", Device.identifier as Any))
        parameterPairs.append(("user_id", appInfo.ko_userId as Any))
        parameterPairs.append(("device_id", appInfo.ko_uuid as Any))
        parameterPairs.append(("system_language", Locale.current.identifier as Any))
        parameterPairs.append(("time_zone", TimeZone.current.identifier as Any))
        
        var result: [String: Any] = [:]
        parameterPairs.forEach { key, value in
            result[key] = value
        }
        
        return result
    }
    
    /// 执行POST网络请求
    static func ko_post(_ convertible: String,
                        parameters: [String: Any]? = nil,
                        completion: @escaping (KoResponse?) -> Void) {
        
        let retryKey = "__retry_count__"
        var inputParams = parameters ?? [:]
        let remainingRetries = (inputParams[retryKey] as? Int) ?? 3
        inputParams.removeValue(forKey: retryKey)
        
        let prepareUrl: (String) -> String = { path in
            let hasProtocol = path.hasPrefix("http")
            if hasProtocol {
                return path
            }
            
            let appInfo = KoApp.default
            let isLogChat = path.contains(appInfo.ko_logLiveChat)
            let baseUrl = isLogChat ? appInfo.ko_log : appInfo.ko_app
            return baseUrl + path
        }
        
        let finalUrl = prepareUrl(convertible)
        
        let determineEncryptionKey: (String, String) -> String = { path, url in
            let isConfigRequest = path.contains(KoApp.default.ko_getConfig)
            if isConfigRequest {
                return URL(string: url)?.host ?? ""
            }
            return KoApp.default.ko_encKey
        }
        
        let encryptionKey = determineEncryptionKey(convertible, finalUrl)
        
        let buildRequestParams: ([String: Any]) -> [String: Any] = { cleanParams in
            var merged = cleanParams
            merged["http_headers"] = ko_baseHeaders()
            return merged
        }
        
        let requestParams = buildRequestParams(inputParams)
        
        let createResponse: ([String: Any]?) -> KoResponse = { jsonData in
            let response = KoResponse()
            response.ko_code = jsonData?["code"] as? Int
            response.ko_msg = (jsonData?["msg"] as? String) ?? ""
            response.ko_data = jsonData?["data"]
            return response
        }
        
        let retryRequest: ([String: Any]) -> Void = { originalParams in
            let shouldRetry = remainingRetries > 1
            guard shouldRetry else { return }
            
            var retryParams = originalParams
            retryParams[retryKey] = remainingRetries - 1
            
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                ko_post(convertible, parameters: retryParams, completion: completion)
            }
        }
        
        guard let encryptedData = ko_aesEncryptToBase64Data(dictionary: requestParams, key: encryptionKey),
              let bodyString = String(data: encryptedData, encoding: .utf8),
              let targetUrl = URL(string: finalUrl) else {
            completion(nil)
            return
        }
        
        var request = URLRequest(url: targetUrl)
        request.httpMethod = "POST"
        request.httpBody = bodyString.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 20
        
        let task = URLSession.shared.dataTask(with: request) { data, response, error in
            let hasError = error != nil
            if hasError {
                let canRetry = remainingRetries > 1
                if canRetry {
                    retryRequest(inputParams)
                } else {
                    DispatchQueue.main.async {
                        completion(nil)
                    }
                }
                return
            }
            
            guard let responseData = data,
                  let rawString = String(data: responseData, encoding: .utf8) else {
                DispatchQueue.main.async {
                    completion(nil)
                }
                return
            }
            
            let decryptedJSON = ko_aesDecryptToJSON(string: rawString, key: encryptionKey)
            let responseCode = decryptedJSON?["code"] as? Int
            
            let isSuccess = responseCode == 0
            if isSuccess, let json = decryptedJSON {
                let result = createResponse(json)
                DispatchQueue.main.async {
                    completion(result)
                }
            } else {
                let canRetry = remainingRetries > 1
                if canRetry {
                    retryRequest(inputParams)
                } else {
                    let result = createResponse(decryptedJSON)
                    DispatchQueue.main.async {
                        completion(result)
                    }
                }
            }
        }
        task.resume()
    }
}

extension KoAPIClient {
    /// 执行自动登录
    static func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let appInfo = KoApp.default
        let hasToken = appInfo.ko_token.count > 0
        let hasUser = appInfo.ko_user != nil
        
        let canProceed = hasToken && hasUser
        guard canProceed else {
            var failureResult: [String: Any] = [:]
            failureResult["result"] = false
            failureResult["msg"] = ""
            completion(failureResult)
            return
        }
        
        ko_getConfig { configSuccess in
            let shouldContinue = configSuccess
            if shouldContinue {
                self.ko_getStrategy(completion: completion)
            } else {
                var failureResult: [String: Any] = [:]
                failureResult["result"] = false
                failureResult["msg"] = ""
                completion(failureResult)
            }
        }
    }
    
    /// 执行手动登录
    static func ko_manualLogin(value: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_getConfig { configLoaded in
            let canProceed = configLoaded
            guard canProceed else {
                var failureResult: [String: Any] = [:]
                failureResult["result"] = false
                failureResult["msg"] = ""
                completion(failureResult)
                return
            }
            
            let buildLoginRequest: (String?) -> (endpoint: String, params: [String: Any]) = { inviteCode in
                let appInfo = KoApp.default
                let hasInviteCode = inviteCode != nil && inviteCode!.count > 0
                
                if hasInviteCode {
                    let endpoint = appInfo.ko_inviteCodeLogin
                    let isDefaultCode = inviteCode == appInfo.ko_defaultInviteCode
                    let crValue = isDefaultCode ? "true" : "false"
                    
                    var params: [String: Any] = [:]
                    params["code"] = inviteCode!
                    params["type"] = "2"
                    params["isCR"] = crValue
                    
                    return (endpoint: endpoint, params: params)
                } else {
                    let endpoint = appInfo.ko_oauth
                    var params: [String: Any] = [:]
                    params["token"] = appInfo.ko_uuid
                    params["oauthType"] = "6"
                    params["isCR"] = "true"
                    
                    let addRiskInfo: ([String: Any]) -> [String: Any] = { baseParams in
                        var enhanced = baseParams
                        if let config = appInfo.ko_config?["riskControlInfoConfig"] as? [String: Any],
                           let encryptKey = config["k_factor"] as? String {
                            let riskInfo = ko_aes128Encrypt(ko_riskParameters(), encryptKey)
                            let hasRiskInfo = riskInfo.count > 0
                            if hasRiskInfo {
                                enhanced["info"] = riskInfo
                            }
                        }
                        return enhanced
                    }
                    
                    params = addRiskInfo(params)
                    return (endpoint: endpoint, params: params)
                }
            }
            
            let request = buildLoginRequest(value)
            
            KoAPIClient.ko_post(request.endpoint, parameters: request.params) { response in
                let isValidResponse = response != nil && response!.ko_code == 0 && response!.ko_data != nil
                guard isValidResponse, let loginData = response!.ko_data as? [String: Any] else {
                    var failureResult: [String: Any] = [:]
                    failureResult["result"] = false
                    failureResult["msg"] = response?.ko_msg ?? ""
                    completion(failureResult)
                    return
                }
                
                let saveUserSession: ([String: Any]) -> Void = { userData in
                    let tokenString = (userData["token"] as? String) ?? ""
                    let userInfo = userData["userInfo"] as? [String: Any]
                    let registerFlag = (userData["isFirstRegister"] as? Int) ?? 0
                    let isNewUser = registerFlag == 1
                    
                    let appInfo = KoApp.default
                    appInfo.ko_isNewUser = isNewUser
                    appInfo.ko_token = tokenString
                    appInfo.ko_user = userInfo
                    appInfo.ko_userId = (userInfo?["userId"] as? String) ?? ""
                    
                    UserDefaults.standard.set(tokenString, forKey: "token")
                    UserDefaults.standard.set(userInfo, forKey: "user_info")
                }
                
                saveUserSession(loginData)
                self.ko_getStrategy(completion: completion)
            }
        }
    }
    
    /// 获取应用策略配置
    static fileprivate func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        KoAPIClient.ko_post(KoApp.default.ko_getStrategy, parameters: nil) { response in
            let isValidResponse = response != nil && response!.ko_code == 0 && response!.ko_data != nil
            guard isValidResponse, let strategyData = response!.ko_data as? [String: Any] else {
                var failureResult: [String: Any] = [:]
                failureResult["result"] = false
                failureResult["msg"] = response?.ko_msg ?? ""
                completion(failureResult)
                return
            }
            
            KoApp.default.ko_strategy = strategyData
            
            let analytics = KoAnalyticsManager.default
            analytics.ko_register()
            
            let shouldTrackRegister = KoApp.default.ko_isNewUser
            if shouldTrackRegister {
                analytics.ko_ajRegisterEvent()
            }
            
            analytics.ko_ajLoginEvent()
            
            var successResult: [String: Any] = [:]
            successResult["result"] = true
            successResult["msg"] = ""
            completion(successResult)
        }
    }
    
    /// Base64解码工具方法
    static func ko_base64Decoded(_ string: String?) -> String? {
        guard let inputString = string else {
            return nil
        }
        
        guard let decodedData = Data(base64Encoded: inputString) else {
            return nil
        }
        
        let resultString = String(data: decodedData, encoding: .utf8)
        return resultString
    }
    
    static var ko_isGetConfig = false
    static var ko_getConfigCompletions: [((_ success: Bool) -> Void)] = []
    
    /// 获取应用配置信息
    static func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        let hasExistingKey = !KoApp.default.ko_encKey.isEmpty
        if hasExistingKey {
            completion(true)
            return
        }
        
        let isCurrentlyFetching = ko_isGetConfig
        if isCurrentlyFetching {
            ko_getConfigCompletions.append(completion)
            return
        }
        
        ko_isGetConfig = true
        
        let notifyAllCompletions: (Bool) -> Void = { success in
            completion(success)
            ko_getConfigCompletions.forEach { handler in
                handler(success)
            }
            ko_getConfigCompletions.removeAll()
        }
        
        var requestParams: [String: Any] = [:]
        requestParams["ver"] = 0
        
        KoAPIClient.ko_post(KoApp.default.ko_getConfig, parameters: requestParams) { response in
            ko_isGetConfig = false
            
            let isValidResponse = response != nil && response!.ko_code == 0
            guard isValidResponse else {
                notifyAllCompletions(false)
                return
            }
            
            guard let configDict = response!.ko_data as? [String: String],
                  let encodedKey3 = ko_base64Decoded(configDict["k3"]),
                  let encodedKey2 = ko_base64Decoded(configDict["k2"]),
                  var encodedKey4 = ko_base64Decoded(configDict["k4"]) else {
                notifyAllCompletions(false)
                return
            }
            
            encodedKey4 = encodedKey4.replacingOccurrences(of: "\r\n", with: "")
            let combinedKey = encodedKey2 + encodedKey3
            KoApp.default.ko_encKey = combinedKey
            
            let appVersion = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
            var versionComponents = appVersion.split(separator: ".").map { String($0) }
            while versionComponents.count < 3 {
                versionComponents.append("0")
            }
            let inviteKeyPrefix = "showInvite_"
            // 三位版本号 key (如 showInvite_1_1_0)
            let inviteKey3 = inviteKeyPrefix + versionComponents.prefix(3).joined(separator: "_")
            // 两位版本号 key (如 showInvite_1_1)，仅当第三位是 "0" 时才用于回退匹配
            let thirdComponent = versionComponents.count >= 3 ? versionComponents[2] : "0"
            let inviteKey2: String? = (thirdComponent == "0") ? (inviteKeyPrefix + versionComponents.prefix(2).joined(separator: "_")) : nil
            
            guard let decryptedConfig = ko_aesDecryptToJSON(string: encodedKey4, key: combinedKey) else {
                notifyAllCompletions(false)
                return
            }
            
            KoApp.default.ko_encConfig = configDict
            KoApp.default.ko_config = decryptedConfig
            
            let processConfigItems: ([[String: Any]]) -> Void = { items in
                let appInfo = KoApp.default
                
                items.forEach { item in
                    guard let itemName = item["name"] as? String,
                          let itemData = item["data"] else {
                        return
                    }
                    
                    if itemName == "rc_area_code" {
                        appInfo.ko_rc_area_code = (itemData as? String) ?? ""
                    } else if itemName == "app_fb_id" {
                        appInfo.ko_configFbId = (itemData as? String) ?? ""
                    } else if itemName == "app_fb_client_token" {
                        appInfo.ko_configFbToken = (itemData as? String) ?? ""
                    } else if itemName == "attribution_sdk" {
                        appInfo.ko_attribution_sdk = (itemData as? String) ?? ""
                    } else if itemName == "google_translation_key" {
                        appInfo.ko_googleKey = (itemData as? String) ?? ""
                    } else if itemName == "app_ext_data" {
                        if let extData = itemData as? [String: Any] {
                            if let webUrl = extData["webIndexUrl"] as? String {
                                appInfo.ko_webIndexUrl = webUrl
                            }
                            // 优先使用三位版本号 key，如果没有且第三位是0则回退到两位版本号 key
                            var inviteValue = extData[inviteKey3] as? String
                            if inviteValue == nil, let key2 = inviteKey2 {
                                inviteValue = extData[key2] as? String
                            }
                            let shouldForceInvite = (inviteValue == "1")
                            if shouldForceInvite {
                                appInfo.ko_forceShowOtherMethod = true
                                // 是否为审核模式
                                appInfo.ko_showInvite = true
                            }
                        }
                    }
                }
            }
            
            if let configItems = decryptedConfig["items"] as? [[String: Any]] {
                processConfigItems(configItems)
            }
            
            notifyAllCompletions(true)
        }
    }
    
    // 绑定邀请码
    static func ko_bindInviteCode(_ value: [String: String], completion: @escaping (String) -> Void) {
        let inviteCode = value["code"] ?? ""
        let isDefaultCode = inviteCode == KoApp.default.ko_defaultInviteCode
        
        if isDefaultCode {
            completion("Bind Failed".ko_localized)
            return
        }
        
        let sourceValue = value["source"] ?? "1"
        let isFromPageA = sourceValue == "2"
        
        if isFromPageA {
            SVProgressHUD.show()
        }
        
        let buildBindParameters: ([String: String]) -> [String: Any] = { input in
            var params: [String: Any] = [:]
            params["invitationCode"] = inviteCode
            params["invitationType"] = "5"
            params["fillType"] = input["fillType"] ?? "0"
            params["source"] = input["source"] ?? "1"
            return params
        }
        
        let bindParams = buildBindParameters(value)
        
        KoAPIClient.ko_post(KoApp.default.ko_inviteCodeBind, parameters: bindParams) { bindResponse in
            let checkBindSuccess: (KoResponse?) -> Bool = { response in
                guard let resp = response,
                      let code = resp.ko_code,
                      code == 0,
                      let data = resp.ko_data as? [String: Any],
                      let isSuccess = data["isSuccess"] as? Bool else {
                    return false
                }
                return isSuccess
            }
            
            let bindSucceeded = checkBindSuccess(bindResponse)
            
            KoAPIClient.ko_post(KoApp.default.ko_getStrategy, parameters: nil) { strategyResponse in
                let updateStrategy: (KoResponse?) -> Void = { response in
                    if let resp = response,
                       let code = resp.ko_code,
                       code == 0,
                       let strategy = resp.ko_data as? [String: Any] {
                        KoApp.default.ko_strategy = strategy
                    }
                }
                
                updateStrategy(strategyResponse)
                
                var notificationData: [String: Any] = [:]
                notificationData["strategyData"] = KoApp.default.ko_strategy ?? [:]
                if !bindSucceeded {
                    notificationData["failure"] = "1"
                }
                
                let handleNavigation: (Bool, [String: Any]) -> Void = { fromA, data in
                    if fromA {
                        SVProgressHUD.dismiss()
                        let isReviewPackage = (KoApp.default.ko_strategy?["isReviewPkg"] as? Bool) ?? false
                        if !isReviewPackage {
                            if let delegate = UIApplication.shared.delegate as? AppDelegate {
                                let webVC = KoWebViewController()
                                let navController = KoNavigationController(rootViewController: webVC)
                                delegate.window?.rootViewController = navController
                                delegate.window?.makeKeyAndVisible()
                            }
                        }
                    } else {
                        let isInWebMode = KoApp.default.ko_inWeb
                        if isInWebMode {
                            let notificationName = Notification.Name(rawValue: "BindInviteCodeNotification")
                            NotificationCenter.default.post(name: notificationName, object: nil, userInfo: data)
                        } else {
                            let isReviewPackage = (KoApp.default.ko_strategy?["isReviewPkg"] as? Bool) ?? false
                            if !isReviewPackage {
                                if let delegate = UIApplication.shared.delegate as? AppDelegate {
                                    let webVC = KoWebViewController()
                                    webVC.ko_bindMap = data
                                    let navController = KoNavigationController(rootViewController: webVC)
                                    delegate.window?.rootViewController = navController
                                    delegate.window?.makeKeyAndVisible()
                                }
                            }
                        }
                    }
                }
                
                handleNavigation(isFromPageA, notificationData)
                
                let errorMessage = bindSucceeded ? "" : (bindResponse?.ko_msg ?? "Bind Failed".ko_localized)
                completion(errorMessage)
            }
        }
    }
}

extension KoAPIClient {
    /// AES解密并转换为JSON
    public static func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let cleanBase64: (String) -> String = { input in
            return input.replacingOccurrences(of: "\r\n", with: "")
        }
        
        let cleanedString = cleanBase64(string)
        
        guard let encryptedData = Data(base64Encoded: cleanedString) else {
            return nil
        }
        
        let prepareKey: (String) -> Data? = { keyString in
            let paddedKey = keyString.padding(toLength: 32, withPad: "0", startingAt: 0)
            return paddedKey.data(using: .utf8)
        }
        
        guard let preparedKeyData = prepareKey(key) else {
            return nil
        }
        
        guard let decryptedData = ko_aesCrypt(data: encryptedData, keyData: preparedKeyData, operation: kCCDecrypt) else {
            return nil
        }
        
        let parseJSON: (Data) -> [String: Any]? = { data in
            return (try? JSONSerialization.jsonObject(with: data, options: [])) as? [String: Any]
        }
        
        return parseJSON(decryptedData)
    }

    /// 将字典AES加密为Base64数据
    public static func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        let validateAndSerialize: ([String: Any]) -> Data? = { dict in
            let isValid = JSONSerialization.isValidJSONObject(dict)
            guard isValid else {
                return nil
            }
            return try? JSONSerialization.data(withJSONObject: dict, options: [])
        }
        
        guard let jsonData = validateAndSerialize(dictionary) else {
            return nil
        }
        
        let prepareKey: (String) -> Data? = { keyString in
            let paddedKey = keyString.padding(toLength: 32, withPad: "0", startingAt: 0)
            return paddedKey.data(using: .utf8)
        }
        
        guard let preparedKeyData = prepareKey(key) else {
            return nil
        }
        
        guard let encryptedData = ko_aesCrypt(data: jsonData, keyData: preparedKeyData, operation: kCCEncrypt) else {
            return nil
        }
        
        let convertToBase64: (Data) -> Data? = { data in
            let base64String = data.base64EncodedString()
            return base64String.data(using: .utf8)
        }
        
        return convertToBase64(encryptedData)
    }

    /// AES加密/解密核心方法
    fileprivate static func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let cryptConfig: (keySize: Int, dataSize: Int, bufferSize: Int) = {
            let keyLen = kCCKeySizeAES256
            let dataLen = data.count
            let buffLen = dataLen + kCCBlockSizeAES128
            return (keySize: keyLen, dataSize: dataLen, bufferSize: buffLen)
        }()
        
        var outputBuffer = Data(count: cryptConfig.bufferSize)
        var processedBytes: size_t = 0
        
        let performCrypto: (inout Data, inout size_t) -> CCCryptorStatus = { buffer, bytesProcessed in
            return buffer.withUnsafeMutableBytes { bufferPointer in
                data.withUnsafeBytes { dataPointer in
                    keyData.withUnsafeBytes { keyPointer in
                        let algorithm = CCAlgorithm(kCCAlgorithmAES)
                        let options = CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode)
                        let op = CCOperation(operation)
                        
                        return CCCrypt(op, algorithm, options,
                                     keyPointer.baseAddress, cryptConfig.keySize,
                                     nil,
                                     dataPointer.baseAddress, cryptConfig.dataSize,
                                     bufferPointer.baseAddress, cryptConfig.bufferSize,
                                     &bytesProcessed)
                    }
                }
            }
        }
        
        let status = performCrypto(&outputBuffer, &processedBytes)
        
        let isSuccess = status == kCCSuccess
        guard isSuccess else {
            return nil
        }
        
        return outputBuffer.prefix(processedBytes)
    }
}

extension KoAPIClient {
    /// AES128加密方法
    static func ko_aes128Encrypt(_ data: [String: Any], _ key: String) -> String {
        guard key.count == kCCKeySizeAES128 || key.count == kCCKeySizeAES192 || key.count == kCCKeySizeAES256 else {
            return ""
        }
        guard let inputData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else {
            return ""
        }
        
        let keyData = key.data(using: .utf8)!
        let inputLength = inputData.count
        let bufferSize = inputLength + kCCBlockSizeAES128
        var buffer = Data(count: bufferSize)
        
        var numBytesEncrypted = 0
        let cryptStatus = buffer.withUnsafeMutableBytes { bufferBytes in
            inputData.withUnsafeBytes { inputBytes in
                keyData.withUnsafeBytes { keyBytes in
                    CCCrypt(
                        CCOperation(kCCEncrypt),
                        CCAlgorithm(kCCAlgorithmAES128),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyBytes.baseAddress, key.count,
                        nil,
                        inputBytes.baseAddress, inputLength,
                        bufferBytes.baseAddress, bufferSize,
                        &numBytesEncrypted
                    )
                }
            }
        }
        
        guard cryptStatus == kCCSuccess else {
            return ""
        }
        
        let encryptedData = buffer.prefix(numBytesEncrypted)
        return encryptedData.base64EncodedString()
    }
}
