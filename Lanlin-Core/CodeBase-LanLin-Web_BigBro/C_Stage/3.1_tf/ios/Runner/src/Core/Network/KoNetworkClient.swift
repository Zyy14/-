//
//  KoNetworkClient.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 请求上下文封装
private class KoRequestContext {
    var ko_url: String = ""
    var ko_params: [String: Any] = [:]
    var ko_encKey: String = ""
    var ko_retriesLeft: Int = 0
    var ko_completion: ((KoNetworkResponse) -> Void)?
    
    func ko_configure(context: [String: Any]) -> Self {
        self.ko_url = context["url"] as? String ?? ""
        self.ko_params = context["params"] as? [String: Any] ?? [:]
        self.ko_encKey = context["key"] as? String ?? ""
        self.ko_retriesLeft = context["retry"] as? Int ?? 0
        self.ko_completion = context["callback"] as? ((KoNetworkResponse) -> Void)
        return self
    }
}

/// 网络请求客户端
public class KoNetworkClient: NSObject {
    
    // MARK: - Properties
    private lazy var ko_encryption: KoEncryption = {
        return KoDependencyContainer.default.ko_encryption
    }()
    private var ko_maxRetryAttempts: Int { return 3 }
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 执行POST请求
    public func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoNetworkResponse) -> Void) {
        let urlResolver: (String) -> String = { [weak self] rawUrl in
            guard let self = self else { return rawUrl }
            return self.ko_resolveFullURL(rawUrl)
        }
        let resolvedURL = urlResolver(url)
        
        let keySelector: (String, String) -> String = { [weak self] originalUrl, fullUrl in
            guard self != nil else { return "" }
            let configPath = KoApp.default.ko_getConfig
            let matchesConfig = originalUrl.contains(configPath)
            switch matchesConfig {
            case true:
                let parsedURL = URL(string: fullUrl)
                return parsedURL?.host ?? ""
            case false:
                return KoApp.default.ko_encKey
            }
        }
        let encKey = keySelector(url, resolvedURL)
        
        var requestParams = parameters ?? [:]
        requestParams["http_headers"] = ko_buildHeaders()
        
        let contextData: [String: Any] = [
            "url": resolvedURL,
            "params": requestParams,
            "key": encKey,
            "retry": ko_maxRetryAttempts,
            "callback": completion
        ]
        let requestContext = KoRequestContext().ko_configure(context: contextData)
        ko_executeRequest(context: requestContext)
    }
    
    /// 构建HTTP请求头
    public func ko_buildHeaders() -> [String: String] {
        let headerChunks: [[String: String]] = [
            ko_buildDeviceHeaders(),
            ko_buildLocaleHeaders(),
            ko_buildAppHeaders(),
            ko_buildAuthHeaders(),
            ko_buildAttributionHeaders(),
            ko_buildRiskControlHeaders()
        ]
        let mergedHeaders = headerChunks.reduce(into: [String: String]()) { result, chunk in
            chunk.forEach { key, value in
                result[key] = value
            }
        }
        return mergedHeaders
    }
    
    /// 构建风控参数
    public func ko_buildRiskParameters() -> [String: Any] {
        let riskDataProviders: [(String, () -> Any)] = [
            ("platform", { "iOS" }),
            ("pkg", { KoApp.default.ko_pkg }),
            ("ver", { Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "" }),
            ("platform_ver", { UIDevice.current.systemVersion }),
            ("model", { [weak self] in self?.ko_fetchDeviceModel() ?? "" }),
            ("user_id", { KoApp.default.ko_userId }),
            ("device_id", { KoApp.default.ko_uuid }),
            ("system_language", { Locale.current.identifier }),
            ("time_zone", { TimeZone.current.identifier })
        ]
        
        var collectedData: [String: Any] = [:]
        riskDataProviders.forEach { pair in
            let (fieldKey, valueProvider) = pair
            collectedData[fieldKey] = valueProvider()
        }
        return collectedData
    }
    
    // MARK: - Private Methods
    
    /// 解析完整URL
    private func ko_resolveFullURL(_ rawUrl: String) -> String {
        let hasProtocol = rawUrl.hasPrefix("http")
        guard !hasProtocol else { return rawUrl }
        
        let logChatPath = KoApp.default.ko_logLiveChat
        let isLogRequest = rawUrl.contains(logChatPath)
        let selectedBase = isLogRequest ? KoApp.default.ko_log : KoApp.default.ko_app
        return selectedBase + rawUrl
    }
    
    /// 获取设备型号
    private func ko_fetchDeviceModel() -> String {
        var systemInfo = utsname()
        uname(&systemInfo)
        let machineData = withUnsafeBytes(of: &systemInfo.machine) { rawBuffer in
            return String(cString: rawBuffer.bindMemory(to: CChar.self).baseAddress!)
        }
        return machineData
    }
    
    /// 构建设备相关headers
    private func ko_buildDeviceHeaders() -> [String: String] {
        let modelIdentifier = ko_fetchDeviceModel()
        return [
            "device-id": KoApp.default.ko_uuid,
            "model": modelIdentifier,
            "platform": "iOS",
            "platform_ver": UIDevice.current.systemVersion
        ]
    }
    
    /// 构建语言区域headers
    private func ko_buildLocaleHeaders() -> [String: String] {
        let currentLocale = Locale.current
        let langCode = currentLocale.languageCode ?? "en"
        let regionCode = currentLocale.regionCode ?? "en"
        return [
            "lang": langCode,
            "sys_lan": langCode,
            "device_lang": langCode,
            "device_country": regionCode,
            "system_language": currentLocale.identifier,
            "time_zone": TimeZone.current.identifier
        ]
    }
    
    /// 构建应用信息headers
    private func ko_buildAppHeaders() -> [String: String] {
        let appInfo = Bundle.main.infoDictionary
        let versionString = appInfo?["CFBundleShortVersionString"] as? String ?? ""
        return [
            "is_anchor": "false",
            "ver": versionString,
            "pkg": KoApp.default.ko_pkg,
            "sec_ver": "0"
        ]
    }
    
    /// 构建认证相关headers
    private func ko_buildAuthHeaders() -> [String: String] {
        let tokenValue = KoApp.default.ko_token
        let hasValidToken = !tokenValue.isEmpty
        guard hasValidToken else { return [:] }
        return [
            "Authorization": "Bearer " + tokenValue,
            "user_id": KoApp.default.ko_userId
        ]
    }
    
    /// 构建归因SDK headers
    private func ko_buildAttributionHeaders() -> [String: String] {
        let sdkType = KoApp.default.ko_attribution_sdk
        let isAppsFlyer = (sdkType == "AF")
        let sdkName = isAppsFlyer ? "AF" : "AJ"
        let versionValue = isAppsFlyer ? (KoApp.default.ko_afVersion ?? "") : (KoApp.default.ko_ajVersion ?? "")
        return [
            "attribution_sdk": sdkName,
            "attribution_sdk_ver": versionValue
        ]
    }
    
    /// 构建风控headers
    private func ko_buildRiskControlHeaders() -> [String: String] {
        let areaCode = KoApp.default.ko_rc_area_code
        let hasAreaCode = !areaCode.isEmpty
        guard hasAreaCode else { return [:] }
        return ["rc_type": areaCode]
    }
    
    /// 执行请求（上下文驱动）
    private func ko_executeRequest(context: KoRequestContext) {
        let encryptionResult = ko_performEncryption(params: context.ko_params, key: context.ko_encKey)
        
        guard let bodyContent = encryptionResult["body"] as? String,
              let targetURL = URL(string: context.ko_url) else {
            ko_deliverResponse(context: context, response: KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil))
            return
        }
        
        let urlRequest = ko_assembleURLRequest(map: ["url": targetURL, "body": bodyContent])
        ko_dispatchNetworkTask(request: urlRequest, context: context)
    }
    
    /// 执行加密操作
    private func ko_performEncryption(params: [String: Any], key: String) -> [String: Any] {
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: params, key: key),
              let bodyString = String(data: encryptedData, encoding: .utf8) else {
            return [:]
        }
        return ["body": bodyString]
    }
    
    /// 组装URL请求
    private func ko_assembleURLRequest(map: [String: Any]) -> URLRequest {
        let targetURL = map["url"] as! URL
        let bodyContent = map["body"] as! String
        
        var request = URLRequest(url: targetURL)
        request.httpMethod = "POST"
        request.httpBody = bodyContent.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 10
        return request
    }
    
    /// 分发网络任务
    private func ko_dispatchNetworkTask(request: URLRequest, context: KoRequestContext) {
        let session = URLSession.shared
        let networkTask = session.dataTask(with: request) { [weak self] responseData, urlResponse, networkError in
            guard let self = self else { return }
            self.ko_processNetworkResult(map: ["data": responseData as Any, "error": networkError as Any], context: context)
        }
        networkTask.resume()
    }
    
    /// 处理网络结果
    private func ko_processNetworkResult(map: [String: Any], context: KoRequestContext) {
        let networkError = map["error"] as? Error
        let responseData = map["data"] as? Data
        
        if let error = networkError {
            ko_handleNetworkError(error: error, context: context)
            return
        }
        
        guard let data = responseData,
              let rawString = String(data: data, encoding: .utf8) else {
            ko_deliverResponse(context: context, response: KoNetworkResponse(code: KoNetworkError.ko_responseError, msg: "response error", data: nil))
            return
        }
        
        ko_processDecryptedResponse(rawString: rawString, context: context)
    }
    
    /// 处理网络错误
    private func ko_handleNetworkError(error: Error, context: KoRequestContext) {
        let canRetry = context.ko_retriesLeft > 1
        switch canRetry {
        case true:
            ko_scheduleRetry(context: context)
        case false:
            ko_deliverResponse(context: context, response: KoNetworkResponse(code: KoNetworkError.ko_networkError, msg: error.localizedDescription, data: nil))
        }
    }
    
    /// 处理解密响应
    private func ko_processDecryptedResponse(rawString: String, context: KoRequestContext) {
        let decryptedJSON = ko_encryption.ko_aesDecryptToJSON(string: rawString, key: context.ko_encKey)
        let responseCode = decryptedJSON?["code"] as? Int
        
        let isSuccessResponse = (responseCode == 0) && (decryptedJSON != nil)
        
        if isSuccessResponse {
            let json = decryptedJSON!
            let successResponse = KoNetworkResponse(code: responseCode!, msg: (json["msg"] as? String) ?? "", data: json["data"])
            ko_deliverResponse(context: context, response: successResponse)
        } else {
            ko_handleDecryptionFailure(decryptedJSON: decryptedJSON, context: context)
        }
    }
    
    /// 处理解密失败
    private func ko_handleDecryptionFailure(decryptedJSON: [String: Any]?, context: KoRequestContext) {
        let canRetry = context.ko_retriesLeft > 1
        switch canRetry {
        case true:
            ko_scheduleRetry(context: context)
        case false:
            let fallbackCode = decryptedJSON?["code"] as? Int ?? KoNetworkError.ko_decryptError
            let fallbackMsg = (decryptedJSON?["msg"] as? String) ?? ""
            let fallbackData = decryptedJSON?["data"]
            ko_deliverResponse(context: context, response: KoNetworkResponse(code: fallbackCode, msg: fallbackMsg, data: fallbackData))
        }
    }
    
    /// 调度重试
    private func ko_scheduleRetry(context: KoRequestContext) {
        context.ko_retriesLeft -= 1
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
            self?.ko_executeRequest(context: context)
        }
    }
    
    /// 投递响应
    private func ko_deliverResponse(context: KoRequestContext, response: KoNetworkResponse) {
        let callback = context.ko_completion
        DispatchQueue.main.async {
            callback?(response)
        }
    }
}
