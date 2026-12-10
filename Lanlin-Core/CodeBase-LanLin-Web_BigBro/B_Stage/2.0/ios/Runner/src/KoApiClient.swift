import Foundation
import CommonCrypto
import DeviceKit
import SVProgressHUD

public class KoResponse {
    init() {}
    public var ko_code: Int?
    public var ko_msg: String?
    public var ko_data: Any?
    
    func ko_toJson() -> [String: Any] {
        // 映射转换模式：字段映射+值转换
        var fieldMappings: [(String, Any)] = []
        
        let codeField = "code"
        let codeDefault = -200
        let finalCode = ko_code ?? codeDefault
        fieldMappings.append((codeField, finalCode))
        
        let msgField = "msg"
        let msgDefault = ""
        let finalMsg = ko_msg ?? msgDefault
        fieldMappings.append((msgField, finalMsg))
        
        let dataField = "data"
        let dataDefault = {} as Any
        let finalData = ko_data ?? dataDefault
        fieldMappings.append((dataField, finalData))
        
        var result: [String: Any] = [:]
        for (key, value) in fieldMappings {
            result[key] = value
        }
        
        return result
    }
}

public class KoAPIClient {
    
    /// 构建设备信息头
    private static func ko_buildDeviceHeaders() -> [String: String] {
        var headers: [String: String] = [:]
        let app = KoApp.default
        headers["device-id"] = app.ko_uuid
        headers["model"] = Device.identifier
        headers["pkg"] = app.ko_pkg
        headers["platform"] = "iOS"
        return headers
    }
    
    /// 构建版本信息头
    private static func ko_buildVersionHeaders() -> [String: String] {
        var headers: [String: String] = [:]
        headers["ver"] = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
        headers["platform_ver"] = UIDevice.current.systemVersion
        headers["sec_ver"] = "0"
        return headers
    }
    
    /// 构建语言地区头
    private static func ko_buildLocaleHeaders() -> [String: String] {
        var headers: [String: String] = [:]
        let locale = Locale.current
        let lang = locale.languageCode ?? "en"
        headers["lang"] = lang
        headers["sys_lan"] = lang
        headers["device_lang"] = lang
        headers["device_country"] = (locale.regionCode ?? "en")
        headers["system_language"] = locale.identifier
        headers["time_zone"] = TimeZone.current.identifier
        headers["is_anchor"] = "false"
        return headers
    }
    
    /// 构建认证信息头
    private static func ko_buildAuthHeaders() -> [String: String] {
        var headers: [String: String] = [:]
        let token = KoApp.default.ko_token
        if !token.isEmpty {
            headers["Authorization"] = "Bearer " + token
            headers["user_id"] = KoApp.default.ko_userId
        }
        return headers
    }
    
    /// 构建归因SDK头
    private static func ko_buildAttributionHeaders() -> [String: String] {
        var headers: [String: String] = [:]
        let app = KoApp.default
        let sdk = app.ko_attribution_sdk
        
        if sdk == "AF" {
            headers["attribution_sdk"] = "AF"
            headers["attribution_sdk_ver"] = app.ko_afVersion ?? ""
        } else {
            headers["attribution_sdk"] = "AJ"
            headers["attribution_sdk_ver"] = app.ko_ajVersion ?? ""
        }
        return headers
    }
    
    /// 构建风控头
    private static func ko_buildRiskHeaders() -> [String: String] {
        var headers: [String: String] = [:]
        let code = KoApp.default.ko_rc_area_code
        if !code.isEmpty {
            headers["rc_type"] = code
        }
        return headers
    }
    
    /// 构建基础HTTP请求头
    public static func ko_baseHeaders() -> [String: String] {
        // 组合模式：各构建器独立生成后合并
        var headerBuilders: [() -> [String: String]] = []
        headerBuilders.append(ko_buildDeviceHeaders)
        headerBuilders.append(ko_buildVersionHeaders)
        headerBuilders.append(ko_buildLocaleHeaders)
        headerBuilders.append(ko_buildAuthHeaders)
        headerBuilders.append(ko_buildAttributionHeaders)
        headerBuilders.append(ko_buildRiskHeaders)
        
        var combinedHeaders: [String: String] = [:]
        for builder in headerBuilders {
            let partialHeaders = builder()
            for (key, value) in partialHeaders {
                combinedHeaders[key] = value
            }
        }
        
        return combinedHeaders
    }
    
    /// 构建风控参数
    public static func ko_riskParameters() -> [String: Any] {
        // 工厂模式：分组构建风控参数集
        var parameterGroups: [[String: Any]] = []
        
        // 组1：平台参数
        var platformGroup: [String: Any] = [:]
        platformGroup["platform"] = "iOS"
        parameterGroups.append(platformGroup)
        
        // 组2：应用参数
        var appGroup: [String: Any] = [:]
        let appConfig = KoApp.default
        appGroup["pkg"] = appConfig.ko_pkg
        appGroup["ver"] = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
        parameterGroups.append(appGroup)
        
        // 组3：设备参数
        var deviceGroup: [String: Any] = [:]
        deviceGroup["platform_ver"] = UIDevice.current.systemVersion
        deviceGroup["model"] = Device.identifier
        parameterGroups.append(deviceGroup)
        
        // 组4：用户参数
        var userGroup: [String: Any] = [:]
        userGroup["user_id"] = appConfig.ko_userId
        userGroup["device_id"] = appConfig.ko_uuid
        parameterGroups.append(userGroup)
        
        // 组5：环境参数
        var envGroup: [String: Any] = [:]
        envGroup["system_language"] = Locale.current.identifier
        envGroup["time_zone"] = TimeZone.current.identifier
        parameterGroups.append(envGroup)
        
        // 合并所有组
        var mergedParams: [String: Any] = [:]
        for group in parameterGroups {
            for (key, value) in group {
                mergedParams[key] = value
            }
        }
        
        return mergedParams
    }
    
    /// 构建完整请求URL
    private static func ko_buildRequestUrl(_ path: String) -> String {
        let hasProtocol = path.hasPrefix("http")
        if hasProtocol {
            return path
        }
        
        let appSettings = KoApp.default
        let chatIdentifier = appSettings.ko_logLiveChat
        let isChatEndpoint = path.contains(chatIdentifier)
        
        let baseUrl = isChatEndpoint ? appSettings.ko_log : appSettings.ko_app
        return baseUrl + path
    }
    
    /// 选择加密密钥策略
    private static func ko_selectEncryptionKey(_ path: String, urlString: String) -> String {
        let configPath = KoApp.default.ko_getConfig
        let needsHostKey = path.contains(configPath)
        
        if needsHostKey {
            let parsedUrl = URL(string: urlString)
            return parsedUrl?.host ?? ""
        }
        
        return KoApp.default.ko_encKey
    }
    
    /// 准备请求参数
    private static func ko_prepareRequestParams(_ params: [String: Any]?) -> [String: Any] {
        var finalParams = params ?? [:]
        let httpHeaders = ko_baseHeaders()
        finalParams["http_headers"] = httpHeaders
        return finalParams
    }
    
    /// 加密并构建请求体
    private static func ko_encryptRequestBody(_ params: [String: Any], key: String) -> String? {
        let encryptedData = ko_aesEncryptToBase64Data(dictionary: params, key: key)
        guard let validData = encryptedData else {
            return nil
        }
        
        let bodyString = String(data: validData, encoding: .utf8)
        return bodyString
    }
    
    /// 创建HTTP请求对象
    private static func ko_createHttpRequest(_ url: URL, body: String) -> URLRequest {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.httpBody = body.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 10
        return request
    }
    
    /// 处理网络响应数据
    private static func ko_processResponseData(_ data: Data?, key: String) -> (success: Bool, json: [String: Any]?) {
        guard let responseData = data else {
            return (false, nil)
        }
        
        let rawString = String(data: responseData, encoding: .utf8)
        guard let validString = rawString else {
            return (false, nil)
        }
        
        let decrypted = ko_aesDecryptToJSON(string: validString, key: key)
        let code = decrypted?["code"] as? Int
        let isSuccess = (code == 0)
        
        return (isSuccess, decrypted)
    }
    
    /// 创建错误响应
    private static func ko_createErrorResponse(_ code: Int, msg: String) -> KoResponse {
        let response = KoResponse()
        response.ko_code = code
        response.ko_msg = msg
        return response
    }
    
    /// 执行POST网络请求
    static func ko_post(_ convertible: String,
                        parameters: [String: Any]? = nil,
                        completion: @escaping (KoResponse) -> Void) {
        
        // 责任链：URL构建→密钥选择→参数准备→请求执行
        let finalUrl = ko_buildRequestUrl(convertible)
        let encryptKey = ko_selectEncryptionKey(convertible, urlString: finalUrl)
        let requestParams = ko_prepareRequestParams(parameters)
        
        // 重试机制
        var executeAttempt: ((Int) -> Void)!
        executeAttempt = { attemptsLeft in
            // 加密请求体
            guard let bodyString = ko_encryptRequestBody(requestParams, key: encryptKey) else {
                completion(ko_createErrorResponse(-100, msg: "encrypt error"))
                return
            }
            
            guard let targetUrl = URL(string: finalUrl) else {
                completion(ko_createErrorResponse(-100, msg: "encrypt error"))
                return
            }
            
            // 创建并执行请求
            let request = ko_createHttpRequest(targetUrl, body: bodyString)
            let task = URLSession.shared.dataTask(with: request) { data, response, error in
                // 错误处理
                if let err = error {
                    if attemptsLeft > 1 {
                        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) {
                            executeAttempt(attemptsLeft - 1)
                        }
                    } else {
                        DispatchQueue.main.async {
                            completion(ko_createErrorResponse(-101, msg: err.localizedDescription))
                        }
                    }
                    return
                }
                
                // 响应处理
                let (isSuccess, jsonData) = ko_processResponseData(data, key: encryptKey)
                
                if isSuccess && jsonData != nil {
                    let result = KoResponse()
                    result.ko_code = jsonData?["code"] as? Int
                    result.ko_msg = (jsonData?["msg"] as? String) ?? ""
                    result.ko_data = jsonData?["data"]
                    DispatchQueue.main.async {
                        completion(result)
                    }
                } else if attemptsLeft > 1 {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) {
                        executeAttempt(attemptsLeft - 1)
                    }
                } else {
                    let result = KoResponse()
                    result.ko_code = jsonData?["code"] as? Int
                    result.ko_msg = (jsonData?["msg"] as? String) ?? ""
                    result.ko_data = jsonData?["data"]
                    DispatchQueue.main.async {
                        completion(result)
                    }
                }
            }
            task.resume()
        }
        
        executeAttempt(3)
    }
}

extension KoAPIClient {
    /// 执行自动登录
    static func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        // 策略模式：前置验证→配置获取→策略加载
        let appData = KoApp.default
        let userToken = appData.ko_token
        let userInfo = appData.ko_user
        
        let hasValidToken = (userToken.count > 0)
        let hasUserInfo = (userInfo != nil)
        let canProceed = hasValidToken && hasUserInfo
        
        guard canProceed else {
            var failureResult: [String: Any] = [:]
            failureResult["result"] = false
            failureResult["msg"] = ""
            completion(failureResult)
            return
        }
        
        ko_getConfig { configSuccess in
            if configSuccess {
                self.ko_getStrategy(completion: completion)
            } else {
                var configFailure: [String: Any] = [:]
                configFailure["result"] = false
                configFailure["msg"] = ""
                completion(configFailure)
            }
        }
    }
    
    /// 执行手动登录
    static func ko_manualLogin(value: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        // 外观模式：配置获取→参数适配→登录请求→数据持久化
        ko_getConfig { configResult in
            guard configResult else {
                var failureData: [String: Any] = [:]
                failureData["result"] = false
                failureData["msg"] = ""
                completion(failureData)
                return
            }
            
            // 策略选择：邀请码登录 vs OAuth登录
            let inviteCode = value
            let hasInviteCode = (inviteCode != nil) && (inviteCode!.count > 0)
            
            var loginEndpoint: String
            var loginParameters: [String: Any]
            
            if hasInviteCode {
                let appConfig = KoApp.default
                loginEndpoint = appConfig.ko_inviteCodeLogin
                
                let codeValue = inviteCode!
                let defaultCode = appConfig.ko_defaultInviteCode
                let isDefaultCode = (codeValue == defaultCode)
                let crFlag = isDefaultCode ? "true" : "false"
                
                loginParameters = [:]
                loginParameters["code"] = codeValue
                loginParameters["type"] = "2"
                loginParameters["isCR"] = crFlag
            } else {
                let appConfig = KoApp.default
                loginEndpoint = appConfig.ko_oauth
                
                let deviceToken = appConfig.ko_uuid
                loginParameters = [:]
                loginParameters["token"] = deviceToken
                loginParameters["oauthType"] = "6"
                loginParameters["isCR"] = "true"
                
                let configData = appConfig.ko_config
                if let riskConfig = configData?["riskControlInfoConfig"] as? [String: Any] {
                    if let encryptionKey = riskConfig["k_factor"] as? String {
                        let riskParams = ko_riskParameters()
                        let encryptedInfo = ko_aes128Encrypt(riskParams, encryptionKey)
                        let hasEncryptedData = (encryptedInfo.count > 0)
                        
                        if hasEncryptedData {
                            loginParameters["info"] = encryptedInfo
                        }
                    }
                }
            }
            
            KoAPIClient.ko_post(loginEndpoint, parameters: loginParameters) { loginResponse in
                let responseCode = loginResponse.ko_code
                let isSuccess = (responseCode == 0)
                let loginData = loginResponse.ko_data as? [String: Any]
                let hasData = (loginData != nil)
                
                guard isSuccess && hasData else {
                    let errorMessage = loginResponse.ko_msg ?? ""
                    var errorResult: [String: Any] = [:]
                    errorResult["result"] = false
                    errorResult["msg"] = errorMessage
                    completion(errorResult)
                    return
                }
                
                let dataDict = loginData!
                let userToken = (dataDict["token"] as? String) ?? ""
                let userInfoDict = dataDict["userInfo"] as? [String: Any]
                let registerFlag = (dataDict["isFirstRegister"] as? Int) ?? 0
                let isNewRegistration = (registerFlag == 1)
                
                let appInstance = KoApp.default
                appInstance.ko_isNewUser = isNewRegistration
                appInstance.ko_token = userToken
                appInstance.ko_user = userInfoDict
                appInstance.ko_userId = (userInfoDict?["userId"] as? String) ?? ""
                
                let storage = UserDefaults.standard
                storage.set(userToken, forKey: "token")
                storage.set(userInfoDict, forKey: "user_info")
                
                self.ko_getStrategy(completion: completion)
            }
        }
    }
    
    /// 获取应用策略配置
    static fileprivate func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        // 观察者模式：策略获取→策略保存→事件分发→回调通知
        let strategyEndpoint = KoApp.default.ko_getStrategy
        
        KoAPIClient.ko_post(strategyEndpoint, parameters: nil) { strategyResponse in
            let responseCode = strategyResponse.ko_code
            let isValidCode = (responseCode == 0)
            let strategyData = strategyResponse.ko_data as? [String: Any]
            let hasStrategyData = (strategyData != nil)
            
            guard isValidCode && hasStrategyData else {
                let errorMsg = strategyResponse.ko_msg ?? ""
                var failureResult: [String: Any] = [:]
                failureResult["result"] = false
                failureResult["msg"] = errorMsg
                completion(failureResult)
                return
            }
            
            let validStrategyData = strategyData!
            let appConfig = KoApp.default
            appConfig.ko_strategy = validStrategyData
            
            let analyticsManager = KoAnalyticsManager.default
            analyticsManager.ko_register()
            
            let isNewUser = appConfig.ko_isNewUser
            if isNewUser {
                analyticsManager.ko_ajRegisterEvent()
            }
            
            analyticsManager.ko_ajLoginEvent()
            
            var successResult: [String: Any] = [:]
            successResult["result"] = true
            successResult["msg"] = ""
            completion(successResult)
        }
    }
    
    /// Base64解码工具方法
    static func ko_base64Decoded(_ string: String?) -> String? {
        // 责任链：验证器→解码器→转换器
        
        // 处理器1：输入验证
        let validator: (String?) -> String? = { input in
            guard let valid = input, valid.count > 0 else {
                return nil
            }
            return valid
        }
        
        let validatedInput = validator(string)
        guard let checkedString = validatedInput else {
            return nil
        }
        
        // 处理器2：Base64解码
        let decoder: (String) -> Data? = { encoded in
            return Data(base64Encoded: encoded)
        }
        
        let decodedData = decoder(checkedString)
        guard let dataResult = decodedData else {
            return nil
        }
        
        // 处理器3：字符串转换
        let converter: (Data) -> String? = { data in
            return String(data: data, encoding: .utf8)
        }
        
        return converter(dataResult)
    }
    
    static var ko_isGetConfig = false
    static var ko_getConfigCompletions: [((_ success: Bool) -> Void)] = []
    
    /// 获取应用配置信息
    static func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        // 单例模式+状态管理：缓存检查→并发控制→配置获取→解析分发
        
        // 阶段1：缓存验证
        let appInstance = KoApp.default
        let cachedKey = appInstance.ko_encKey
        let hasCachedConfig = !cachedKey.isEmpty
        
        if hasCachedConfig {
            completion(true)
            return
        }
        
        // 阶段2：并发请求控制
        let isRequestInProgress = ko_isGetConfig
        if isRequestInProgress {
            ko_getConfigCompletions.append(completion)
            return
        }
        
        ko_isGetConfig = true
        
        // 阶段3：网络请求配置数据
        let configEndpoint = appInstance.ko_getConfig
        var requestParams: [String: Any] = [:]
        requestParams["ver"] = 0
        
        KoAPIClient.ko_post(configEndpoint, parameters: requestParams) { configResponse in
            ko_isGetConfig = false
            
            let responseCode = configResponse.ko_code
            let isSuccessCode = (responseCode == 0)
            
            guard isSuccessCode else {
                completion(false)
                
                for pendingCallback in ko_getConfigCompletions {
                    pendingCallback(false)
                }
                ko_getConfigCompletions.removeAll()
                return
            }
            // 阶段4：密钥解码和组装
            let responseDict = configResponse.ko_data as? [String: String]
            guard let configDict = responseDict else {
                completion(false)
                for pendingCallback in ko_getConfigCompletions {
                    pendingCallback(false)
                }
                ko_getConfigCompletions.removeAll()
                return
            }
            
            let key3Encoded = configDict["k3"]
            let key2Encoded = configDict["k2"]
            let key4Encoded = configDict["k4"]
            
            guard let key3Decoded = ko_base64Decoded(key3Encoded),
                  let key2Decoded = ko_base64Decoded(key2Encoded),
                  let key4DecodedRaw = ko_base64Decoded(key4Encoded) else {
                completion(false)
                for pendingCallback in ko_getConfigCompletions {
                    pendingCallback(false)
                }
                ko_getConfigCompletions.removeAll()
                return
            }
            
            let key4Cleaned = key4DecodedRaw.replacingOccurrences(of: "\r\n", with: "")
            let compositeKey = key2Decoded + key3Decoded
            appInstance.ko_encKey = compositeKey
            
            // 阶段5：版本标识构建（标准化为三位版本号，兼容服务端两位版本号配置）
            let bundleInfo = Bundle.main.infoDictionary
            let appVersion = (bundleInfo?["CFBundleShortVersionString"] as? String ?? "")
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
            
            // 阶段6：配置数据解密和解析
            let decryptedConfig = ko_aesDecryptToJSON(string: key4Cleaned, key: compositeKey)
            guard let validConfig = decryptedConfig else {
                completion(false)
                for pendingCallback in ko_getConfigCompletions {
                    pendingCallback(false)
                }
                ko_getConfigCompletions.removeAll()
                return
            }
            
            appInstance.ko_encConfig = configDict
            appInstance.ko_config = validConfig
            
            // 阶段7：配置项提取和映射
            let configItems = validConfig["items"] as? [[String: Any]]
            
            if let itemsArray = configItems {
                var filterKeys: [String] = []
                filterKeys.append("rc_area_code")
                filterKeys.append("app_fb_id")
                filterKeys.append("app_fb_client_token")
                filterKeys.append("attribution_sdk")
                filterKeys.append("app_ext_data")
                filterKeys.append("google_translation_key")
                
                var extractedData: [String: Any] = [:]
                
                for configItem in itemsArray {
                    let itemName = configItem["name"] as? String
                    let itemData = configItem["data"]
                    
                    if let validName = itemName, filterKeys.contains(validName), let validData = itemData {
                        extractedData[validName] = validData
                    }
                }
                
                let rcCode = (extractedData["rc_area_code"] as? String) ?? ""
                let fbId = (extractedData["app_fb_id"] as? String) ?? ""
                let fbToken = (extractedData["app_fb_client_token"] as? String) ?? ""
                let attrSdk = (extractedData["attribution_sdk"] as? String) ?? ""
                let googleKey = (extractedData["google_translation_key"] as? String) ?? ""
                
                appInstance.ko_rc_area_code = rcCode
                appInstance.ko_configFbId = fbId
                appInstance.ko_configFbToken = fbToken
                appInstance.ko_attribution_sdk = attrSdk
                appInstance.ko_googleKey = googleKey
                
                let extData = extractedData["app_ext_data"] as? [String: Any]
                if let extensionData = extData {
                    let webUrl = extensionData["webIndexUrl"] as? String
                    if let validWebUrl = webUrl {
                        appInstance.ko_webIndexUrl = validWebUrl
                    }
                    
                    // 优先使用三位版本号 key，如果没有且第三位是0则回退到两位版本号 key
                    var inviteValue = extensionData[inviteKey3] as? String
                    if inviteValue == nil, let key2 = inviteKey2 {
                        inviteValue = extensionData[key2] as? String
                    }
                    let shouldForceInvite = (inviteValue == "1")
                    if shouldForceInvite {
                        appInstance.ko_forceShowOtherMethod = true
                        // 是否为审核模式
                        appInstance.ko_showInvite = true
                    }
                    

                }
            }
            
            completion(true)
            for pendingCallback in ko_getConfigCompletions {
                pendingCallback(true)
            }
            ko_getConfigCompletions.removeAll()
        }
    }
    
    // 绑定邀请码
    static func ko_bindInviteCode(_ value: [String: String], completion: @escaping (String) -> Void) {
        // 命令模式+事件分发：参数验证→请求构建→绑定执行→策略更新→页面路由
        
        // 阶段1：邀请码验证
        let inviteCode = value["code"] ?? ""
        let defaultCode = KoApp.default.ko_defaultInviteCode
        let isDefaultCode = (inviteCode == defaultCode)
        
        if isDefaultCode {
            let failureMessage = "Bind Failed".ko_localized
            completion(failureMessage)
            return
        }
        
        // 阶段2：来源检测和UI处理
        let sourceValue = value["source"]
        let isFromPageA = (sourceValue == "2")
        
        if isFromPageA {
            SVProgressHUD.show()
        }
        
        // 阶段3：参数构建
        let fillTypeValue = value["fillType"] ?? "0"
        let sourceValueFinal = value["source"] ?? "1"
        
        var bindParameters: [String: String] = [:]
        bindParameters["invitationCode"] = inviteCode
        bindParameters["invitationType"] = "5"
        bindParameters["fillType"] = fillTypeValue
        bindParameters["source"] = sourceValueFinal
        
        // 阶段4：绑定请求执行
        let bindEndpoint = KoApp.default.ko_inviteCodeBind
        KoAPIClient.ko_post(bindEndpoint, parameters: bindParameters) { bindResponse in
            // 结果解析
            var bindSuccess = false
            let bindCode = bindResponse.ko_code
            let isValidCode = (bindCode == 0)
            
            if isValidCode {
                let bindData = bindResponse.ko_data as? [String: Any]
                if let responseData = bindData {
                    let successFlag = responseData["isSuccess"] as? Bool
                    bindSuccess = (successFlag == true)
                }
            }
            
            // 阶段5：策略配置更新
            let strategyEndpoint = KoApp.default.ko_getStrategy
            KoAPIClient.ko_post(strategyEndpoint, parameters: nil) { strategyResponse in
                let strategyCode = strategyResponse.ko_code
                let isStrategySuccess = (strategyCode == 0)
                
                if isStrategySuccess {
                    let strategyData = strategyResponse.ko_data as? [String: Any]
                    if let validStrategy = strategyData {
                        KoApp.default.ko_strategy = validStrategy
                    }
                }
                
                // 阶段6：回调数据组装
                let currentStrategy = KoApp.default.ko_strategy ?? [:]
                var resultMap: [String: Any] = [:]
                resultMap["strategyData"] = currentStrategy
                
                let hasBindFailure = !bindSuccess
                if hasBindFailure {
                    resultMap["failure"] = "1"
                }
                
                // 阶段7：UI和路由处理（基于来源）
                if isFromPageA {
                    SVProgressHUD.dismiss()
                    
                    let strategyDict = KoApp.default.ko_strategy
                    let isReviewPackage = (strategyDict?["isReviewPkg"] as? Bool) == true
                    
                    if !isReviewPackage {
                        let appDelegateInstance = UIApplication.shared.delegate as? AppDelegate
                        if let validDelegate = appDelegateInstance {
                            let webController = KoWebViewController()
                            let navigationController = KoNavigationController(rootViewController: webController)
                            validDelegate.window?.rootViewController = navigationController
                            validDelegate.window?.makeKeyAndVisible()
                        }
                    }
                } else {
                    let isInWebView = KoApp.default.ko_inWeb
                    
                    if !isInWebView {
                        let strategyDict = KoApp.default.ko_strategy
                        let isReviewPackage = (strategyDict?["isReviewPkg"] as? Bool) == true
                        
                        if !isReviewPackage {
                            let appDelegateInstance = UIApplication.shared.delegate as? AppDelegate
                            if let validDelegate = appDelegateInstance {
                                let webController = KoWebViewController()
                                webController.ko_bindMap = resultMap
                                let navigationController = KoNavigationController(rootViewController: webController)
                                validDelegate.window?.rootViewController = navigationController
                                validDelegate.window?.makeKeyAndVisible()
                            }
                        }
                    } else {
                        let notificationName = Notification.Name(rawValue: "BindInviteCodeNotification")
                        let notificationCenter = NotificationCenter.default
                        notificationCenter.post(name: notificationName, object: nil, userInfo: resultMap)
                    }
                }
                
                // 阶段8：完成回调
                let finalMessage: String
                if bindSuccess {
                    finalMessage = ""
                } else {
                    let errorMessage = bindResponse.ko_msg ?? "Bind Failed".ko_localized
                    finalMessage = errorMessage
                }
                completion(finalMessage)
            }
        }
    }
}

extension KoAPIClient {
    /// 清理Base64字符串
    private static func ko_cleanBase64String(_ input: String) -> String {
        // 字符串处理器：分段处理换行符
        let searchPattern = "\r\n"
        let replaceWith = ""
        
        var segments: [String] = []
        let components = input.components(separatedBy: searchPattern)
        
        for component in components {
            segments.append(component)
        }
        
        let joinedResult = segments.joined(separator: replaceWith)
        return joinedResult
    }
    
    /// 准备AES密钥数据
    private static func ko_prepareKeyData(_ key: String, targetLength: Int) -> Data? {
        let paddedKey = key.padding(toLength: targetLength, withPad: "0", startingAt: 0)
        return paddedKey.data(using: .utf8)
    }
    
    /// 解析JSON数据
    private static func ko_parseJsonData(_ data: Data) -> [String: Any]? {
        let jsonObject = try? JSONSerialization.jsonObject(with: data, options: [])
        return jsonObject as? [String: Any]
    }
    
    /// AES解密并转换为JSON
    public static func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        // 管道处理：清理→解码→密钥准备→解密→JSON解析
        
        // 阶段1：清理Base64字符串
        let cleanedString = ko_cleanBase64String(string)
        
        // 阶段2：Base64解码
        let decodedData = Data(base64Encoded: cleanedString)
        guard let encryptedBytes = decodedData else {
            return nil
        }
        
        // 阶段3：密钥准备
        let keyLength = 32
        guard let preparedKey = ko_prepareKeyData(key, targetLength: keyLength) else {
            return nil
        }
        
        // 阶段4：AES解密
        let decryptOperation = kCCDecrypt
        var decryptParams: [String: Any] = [:]
        decryptParams["data"] = encryptedBytes
        decryptParams["keyData"] = preparedKey
        decryptParams["operation"] = decryptOperation
        
        let decryptedBytes = ko_aesCrypt(decryptParams)
        guard let plainData = decryptedBytes else {
            return nil
        }
        
        // 阶段5：JSON解析
        return ko_parseJsonData(plainData)
    }

    /// 验证并序列化字典
    private static func ko_serializeDictionary(_ dict: [String: Any]) -> Data? {
        let isValid = JSONSerialization.isValidJSONObject(dict)
        guard isValid else {
            return nil
        }
        
        let serialized = try? JSONSerialization.data(withJSONObject: dict, options: [])
        return serialized
    }
    
    /// 编码为Base64数据
    private static func ko_encodeToBase64Data(_ data: Data) -> Data? {
        let base64String = data.base64EncodedString()
        return base64String.data(using: .utf8)
    }
    
    /// 将字典AES加密为Base64数据
    public static func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        // 构建器模式：验证→序列化→密钥准备→加密→Base64编码
        
        // 阶段1：验证并序列化
        guard let jsonBytes = ko_serializeDictionary(dictionary) else {
            return nil
        }
        
        // 阶段2：密钥准备
        let requiredKeyLength = 32
        guard let keyBytes = ko_prepareKeyData(key, targetLength: requiredKeyLength) else {
            return nil
        }
        
        // 阶段3：执行AES加密
        let encryptOperation = kCCEncrypt
        var encryptParams: [String: Any] = [:]
        encryptParams["data"] = jsonBytes
        encryptParams["keyData"] = keyBytes
        encryptParams["operation"] = encryptOperation
        
        guard let encryptedBytes = ko_aesCrypt(encryptParams) else {
            return nil
        }
        
        // 阶段4：Base64编码
        return ko_encodeToBase64Data(encryptedBytes)
    }

    /// 计算加密缓冲区大小
    private static func ko_calculateBufferSize(_ dataSize: Int) -> Int {
        let blockSize = kCCBlockSizeAES128
        return dataSize + blockSize
    }
    
    /// 配置加密参数
    private static func ko_configureCryptParams() -> (keySize: Int, algorithm: Int, options: Int) {
        let keySize = kCCKeySizeAES256
        let algorithm = kCCAlgorithmAES
        let options = kCCOptionPKCS7Padding | kCCOptionECBMode
        return (keySize, algorithm, options)
    }
    
    /// 执行CCCrypt操作
    private static func ko_executeCCCrypt(_ params: [String: Any], buffer: inout Data) -> (status: Int, bytesProcessed: Int) {
        let operation = params["operation"] as! Int
        let data = params["data"] as! Data
        let keyData = params["keyData"] as! Data
        
        var processedBytes: size_t = 0
        let config = ko_configureCryptParams()
        let dataSize = data.count
        let bufferSize = buffer.count
        
        let status = buffer.withUnsafeMutableBytes { bufferPtr in
            data.withUnsafeBytes { dataPtr in
                keyData.withUnsafeBytes { keyPtr in
                    CCCrypt(CCOperation(operation),
                            CCAlgorithm(config.algorithm),
                            CCOptions(config.options),
                            keyPtr.baseAddress, config.keySize,
                            nil,
                            dataPtr.baseAddress, dataSize,
                            bufferPtr.baseAddress, bufferSize,
                            &processedBytes)
                }
            }
        }
        
        return (Int(status), processedBytes)
    }
    
    /// AES加密/解密核心方法
    fileprivate static func ko_aesCrypt(_ cryptParams: [String: Any]) -> Data? {
        // 分阶段处理：缓冲区准备→执行加密→结果提取
        
        let data = cryptParams["data"] as! Data
        let keyData = cryptParams["keyData"] as! Data
        let operation = cryptParams["operation"] as! Int
        
        // 阶段1：缓冲区准备
        let inputSize = data.count
        let requiredBufferSize = ko_calculateBufferSize(inputSize)
        var outputBuffer = Data(count: requiredBufferSize)
        
        // 阶段2：执行加密操作
        var execParams: [String: Any] = [:]
        execParams["operation"] = operation
        execParams["data"] = data
        execParams["keyData"] = keyData
        
        let (statusCode, bytesProcessed) = ko_executeCCCrypt(execParams, buffer: &outputBuffer)
        
        // 阶段3：验证状态并提取结果
        let successStatus = kCCSuccess
        guard statusCode == successStatus else {
            return nil
        }
        
        let resultData = outputBuffer.prefix(bytesProcessed)
        return resultData
    }
}

extension KoAPIClient {
    /// 验证AES密钥长度
    private static func ko_validateKeyLength(_ keySize: Int) -> Bool {
        var validSizes: [Int] = []
        validSizes.append(kCCKeySizeAES128)
        validSizes.append(kCCKeySizeAES192)
        validSizes.append(kCCKeySizeAES256)
        
        for validSize in validSizes {
            if keySize == validSize {
                return true
            }
        }
        return false
    }
    
    /// 配置AES128参数
    private static func ko_configureAES128Params(_ keyLength: Int) -> (operation: Int, algorithm: Int, options: Int) {
        let encryptOp = kCCEncrypt
        let aes128Algo = kCCAlgorithmAES128
        let paddingOpts = kCCOptionPKCS7Padding | kCCOptionECBMode
        return (encryptOp, aes128Algo, paddingOpts)
    }
    
    /// 执行AES128加密
    private static func ko_performAES128Encrypt(_ encryptParams: [String: Any]) -> Data? {
        let input = encryptParams["input"] as! Data
        let key = encryptParams["key"] as! Data
        let keyLength = encryptParams["keyLength"] as! Int
        
        let inputSize = input.count
        let blockSize = kCCBlockSizeAES128
        let bufferCapacity = inputSize + blockSize
        var outputBuffer = Data(count: bufferCapacity)
        
        var encryptedBytes = 0
        let params = ko_configureAES128Params(keyLength)
        
        let status = outputBuffer.withUnsafeMutableBytes { outputPtr in
            input.withUnsafeBytes { inputPtr in
                key.withUnsafeBytes { keyPtr in
                    CCCrypt(
                        CCOperation(params.operation),
                        CCAlgorithm(params.algorithm),
                        CCOptions(params.options),
                        keyPtr.baseAddress, keyLength,
                        nil,
                        inputPtr.baseAddress, inputSize,
                        outputPtr.baseAddress, bufferCapacity,
                        &encryptedBytes
                    )
                }
            }
        }
        
        let isSuccess = (status == kCCSuccess)
        guard isSuccess else {
            return nil
        }
        
        return outputBuffer.prefix(encryptedBytes)
    }
    
    /// AES128加密方法
    static func ko_aes128Encrypt(_ data: [String: Any], _ key: String) -> String {
        // 策略模式：验证→序列化→加密→编码
        
        // 阶段1：密钥长度验证
        let keySize = key.count
        let isValidKey = ko_validateKeyLength(keySize)
        guard isValidKey else {
            return ""
        }
        
        // 阶段2：数据序列化
        let jsonOptions = JSONSerialization.WritingOptions.prettyPrinted
        let serializedData = try? JSONSerialization.data(withJSONObject: data, options: jsonOptions)
        guard let jsonBytes = serializedData else {
            return ""
        }
        
        // 阶段3：密钥准备
        let keyBytes = key.data(using: .utf8)
        guard let preparedKey = keyBytes else {
            return ""
        }
        
        // 阶段4：执行加密
        var aes128Params: [String: Any] = [:]
        aes128Params["input"] = jsonBytes
        aes128Params["key"] = preparedKey
        aes128Params["keyLength"] = keySize
        
        let encryptedResult = ko_performAES128Encrypt(aes128Params)
        guard let encryptedBytes = encryptedResult else {
            return ""
        }
        
        // 阶段5：Base64编码
        let base64Result = encryptedBytes.base64EncodedString()
        return base64Result
    }
}
