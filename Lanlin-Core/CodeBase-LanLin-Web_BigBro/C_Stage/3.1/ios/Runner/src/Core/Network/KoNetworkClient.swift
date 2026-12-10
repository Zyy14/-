//
//  KoNetworkClient.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 网络请求客户端
public class KoNetworkClient: NSObject {
    
    // MARK: - Properties
    private lazy var ko_encryption: KoEncryption = {
        return KoDependencyContainer.default.ko_encryption
    }()
    private let ko_retryCount: Int = 3
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 执行POST请求
    public func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoNetworkResponse) -> Void) {
        /* 原实现保留：
        var fullURL = url
        if !url.hasPrefix("http") {
            let baseURL = url.contains(KoApp.default.ko_logLiveChat) ? KoApp.default.ko_log : KoApp.default.ko_app
            fullURL = baseURL + url
        }
        
        let isConfig = url.contains(KoApp.default.ko_getConfig)
        let encryptionKey = isConfig ? (URL(string: fullURL)?.host ?? "") : KoApp.default.ko_encKey
        
        var params = parameters ?? [:]
        params["http_headers"] = ko_buildHeaders()
        
        ko_executeRequest(url: fullURL, parameters: params, encryptionKey: encryptionKey, retryRemaining: ko_retryCount, completion: completion)
        */
        
        let requestConfig = ko_buildRequestConfig(url: url, parameters: parameters)
        ko_dispatchRequest(config: requestConfig, completion: completion)
    }
    
    /// 构建HTTP请求头
    public func ko_buildHeaders() -> [String: String] {
        /* 原实现保留：
        let identifier: String = {
            var sysinfo = utsname()
            uname(&sysinfo)
            return withUnsafeBytes(of: &sysinfo.machine) {
                String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
            }
        }()
        
        var headers: [String: String] = [:]
        headers["device-id"] = KoApp.default.ko_uuid
        headers["model"] = identifier
        headers["lang"] = (Locale.current.languageCode ?? "en")
        headers["sys_lan"] = (Locale.current.languageCode ?? "en")
        headers["is_anchor"] = "false"
        headers["platform"] = "iOS"
        headers["ver"] = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
        headers["pkg"] = KoApp.default.ko_pkg
        headers["time_zone"] = TimeZone.current.identifier
        headers["device_lang"] = (Locale.current.languageCode ?? "en")
        headers["device_country"] = (Locale.current.regionCode ?? "en")
        headers["platform_ver"] = UIDevice.current.systemVersion
        headers["system_language"] = Locale.current.identifier
        headers["sec_ver"] = "0"
        
        if !KoApp.default.ko_token.isEmpty {
            headers["Authorization"] = "Bearer " + KoApp.default.ko_token
            headers["user_id"] = KoApp.default.ko_userId
        }
        
        if KoApp.default.ko_attribution_sdk == "AF" {
            headers["attribution_sdk"] = "AF"
            headers["attribution_sdk_ver"] = KoApp.default.ko_afVersion ?? ""
        } else {
            headers["attribution_sdk"] = "AJ"
            headers["attribution_sdk_ver"] = KoApp.default.ko_ajVersion ?? ""
        }
        
        if !KoApp.default.ko_rc_area_code.isEmpty {
            headers["rc_type"] = KoApp.default.ko_rc_area_code
        }
        
        return headers
        */
        
        let deviceInfo = ko_collectDeviceInfo()
        let baseHeaders = ko_generateBaseHeaders(deviceInfo: deviceInfo)
        let enrichedHeaders = ko_enrichHeaders(base: baseHeaders)
        return enrichedHeaders
    }
    
    /// 构建风控参数
    public func ko_buildRiskParameters() -> [String: Any] {
        /* 原实现保留：
        let identifier: String = {
            var sysinfo = utsname()
            uname(&sysinfo)
            return withUnsafeBytes(of: &sysinfo.machine) {
                String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
            }
        }()
        
        var map: [String: Any] = [:]
        map["platform"] = "iOS"
        map["pkg"] = KoApp.default.ko_pkg
        map["ver"] = Bundle.main.infoDictionary!["CFBundleShortVersionString"] as? String ?? ""
        map["platform_ver"] = UIDevice.current.systemVersion
        map["model"] = identifier
        map["user_id"] = KoApp.default.ko_userId
        map["device_id"] = KoApp.default.ko_uuid
        map["system_language"] = Locale.current.identifier
        map["time_zone"] = TimeZone.current.identifier
        return map
        */
        
        let riskCollectors: [([String: Any]) -> [String: Any]] = [
            ko_collectPlatformRiskData,
            ko_collectDeviceRiskData,
            ko_collectUserRiskData,
            ko_collectEnvironmentRiskData
        ]
        
        var aggregatedData: [String: Any] = [:]
        for collector in riskCollectors {
            let partialData = collector(aggregatedData)
            for (key, value) in partialData {
                aggregatedData[key] = value
            }
        }
        return aggregatedData
    }
    
    // MARK: - Private Methods
    
    /// 执行实际的网络请求
    private func ko_executeRequest(url: String, parameters: [String: Any], encryptionKey: String, retryRemaining: Int, completion: @escaping (KoNetworkResponse) -> Void) {
        /* 原实现保留：
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: encryptionKey),
              let bodyString = String(data: encryptedData, encoding: .utf8),
              let requestURL = URL(string: url) else {
            let response = KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil)
            DispatchQueue.main.async {
                completion(response)
            }
            return
        }
        
        var request = URLRequest(url: requestURL)
        request.httpMethod = "POST"
        request.httpBody = bodyString.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 10
        
        let task = URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            guard let self = self else { return }
            
            if let e = error {
                if retryRemaining > 1 {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                        self.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: retryRemaining - 1, completion: completion)
                    }
                } else {
                    let response = KoNetworkResponse(code: KoNetworkError.ko_networkError, msg: e.localizedDescription, data: nil)
                    DispatchQueue.main.async {
                        completion(response)
                    }
                }
                return
            }
            
            guard let data = data,
                  let rawString = String(data: data, encoding: .utf8) else {
                let response = KoNetworkResponse(code: KoNetworkError.ko_responseError, msg: "response error", data: nil)
                DispatchQueue.main.async {
                    completion(response)
                }
                return
            }
            
            let decryptedJSON = self.ko_encryption.ko_aesDecryptToJSON(string: rawString, key: encryptionKey)
            let code = decryptedJSON?["code"] as? Int
            
            if let code = code, code == 0, let json = decryptedJSON {
                let response = KoNetworkResponse(code: code, msg: (json["msg"] as? String) ?? "", data: json["data"])
                DispatchQueue.main.async {
                    completion(response)
                }
            } else if retryRemaining > 1 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                    self.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: retryRemaining - 1, completion: completion)
                }
            } else {
                let response = KoNetworkResponse(code: decryptedJSON?["code"] as? Int ?? KoNetworkError.ko_decryptError, msg: (decryptedJSON?["msg"] as? String) ?? "", data: decryptedJSON?["data"])
                DispatchQueue.main.async {
                    completion(response)
                }
            }
        }
        task.resume()
        */
        
        ko_prepareEncryptedRequest(url: url, parameters: parameters, key: encryptionKey) { [weak self] requestResult in
            guard let self = self else { return }
            
            let isSuccess = requestResult["success"] as? Bool ?? false
            
            if !isSuccess {
                if let errorResponse = requestResult["error"] as? KoNetworkResponse {
                    DispatchQueue.main.async {
                        completion(errorResponse)
                    }
                }
                return
            }
            
            if let urlRequest = requestResult["request"] as? URLRequest {
                self.ko_performNetworkTask(request: urlRequest, encryptionKey: encryptionKey, retryContext: ["url": url, "parameters": parameters, "retryRemaining": retryRemaining, "encryptionKey": encryptionKey], completion: completion)
            }
        }
    }
    
    private func ko_buildRequestConfig(url: String, parameters: [String: Any]?) -> [String: Any] {
        var config: [String: Any] = [:]
        
        let urlProcessor: (String) -> String = { rawUrl in
            guard !rawUrl.hasPrefix("http") else { return rawUrl }
            let baseSelector = rawUrl.contains(KoApp.default.ko_logLiveChat) ? KoApp.default.ko_log : KoApp.default.ko_app
            return baseSelector + rawUrl
        }
        
        let processedUrl = urlProcessor(url)
        config["fullUrl"] = processedUrl
        
        let keyResolver: (String, String) -> String = { originalUrl, fullUrl in
            let isConfigRequest = originalUrl.contains(KoApp.default.ko_getConfig)
            if isConfigRequest {
                return URL(string: fullUrl)?.host ?? ""
            }
            return KoApp.default.ko_encKey
        }
        
        config["encryptionKey"] = keyResolver(url, processedUrl)
        
        var enrichedParams = parameters ?? [:]
        enrichedParams["http_headers"] = ko_buildHeaders()
        config["parameters"] = enrichedParams
        
        return config
    }
    
    private func ko_dispatchRequest(config: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        guard let fullUrl = config["fullUrl"] as? String,
              let encryptionKey = config["encryptionKey"] as? String,
              let parameters = config["parameters"] as? [String: Any] else {
            let errorResponse = KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil)
            DispatchQueue.main.async {
                completion(errorResponse)
            }
            return
        }
        
        ko_executeRequest(url: fullUrl, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: ko_retryCount, completion: completion)
    }
    
    private func ko_collectDeviceInfo() -> [String: String] {
        var deviceData: [String: String] = [:]
        
        var systemInfo = utsname()
        uname(&systemInfo)
        let machineIdentifier = withUnsafeBytes(of: &systemInfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
        deviceData["model"] = machineIdentifier
        
        deviceData["device-id"] = KoApp.default.ko_uuid
        deviceData["platform_ver"] = UIDevice.current.systemVersion
        
        return deviceData
    }
    
    private func ko_generateBaseHeaders(deviceInfo: [String: String]) -> [String: String] {
        var headers: [String: String] = [:]
        
        let localeProvider: () -> [String: String] = {
            var localeData: [String: String] = [:]
            let langCode = Locale.current.languageCode ?? "en"
            let regionCode = Locale.current.regionCode ?? "en"
            localeData["lang"] = langCode
            localeData["sys_lan"] = langCode
            localeData["device_lang"] = langCode
            localeData["device_country"] = regionCode
            localeData["system_language"] = Locale.current.identifier
            localeData["time_zone"] = TimeZone.current.identifier
            return localeData
        }
        
        let appInfoProvider: () -> [String: String] = {
            var appData: [String: String] = [:]
            appData["platform"] = "iOS"
            appData["ver"] = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
            appData["pkg"] = KoApp.default.ko_pkg
            appData["is_anchor"] = "false"
            appData["sec_ver"] = "0"
            return appData
        }
        
        for (key, value) in deviceInfo {
            headers[key] = value
        }
        
        for (key, value) in localeProvider() {
            headers[key] = value
        }
        
        for (key, value) in appInfoProvider() {
            headers[key] = value
        }
        
        return headers
    }
    
    private func ko_enrichHeaders(base: [String: String]) -> [String: String] {
        var enriched = base
        
        let authEnricher: (inout [String: String]) -> Void = { headers in
            let hasToken = !KoApp.default.ko_token.isEmpty
            guard hasToken else { return }
            headers["Authorization"] = "Bearer " + KoApp.default.ko_token
            headers["user_id"] = KoApp.default.ko_userId
        }
        
        let attributionEnricher: (inout [String: String]) -> Void = { headers in
            let sdkType = KoApp.default.ko_attribution_sdk
            let isAppsFlyer = sdkType == "AF"
            headers["attribution_sdk"] = isAppsFlyer ? "AF" : "AJ"
            headers["attribution_sdk_ver"] = isAppsFlyer ? (KoApp.default.ko_afVersion ?? "") : (KoApp.default.ko_ajVersion ?? "")
        }
        
        let riskControlEnricher: (inout [String: String]) -> Void = { headers in
            let hasRcCode = !KoApp.default.ko_rc_area_code.isEmpty
            guard hasRcCode else { return }
            headers["rc_type"] = KoApp.default.ko_rc_area_code
        }
        
        authEnricher(&enriched)
        attributionEnricher(&enriched)
        riskControlEnricher(&enriched)
        
        return enriched
    }
    
    private func ko_collectPlatformRiskData(_ context: [String: Any]) -> [String: Any] {
        var platformData: [String: Any] = [:]
        platformData["platform"] = "iOS"
        platformData["pkg"] = KoApp.default.ko_pkg
        platformData["ver"] = Bundle.main.infoDictionary!["CFBundleShortVersionString"] as? String ?? ""
        platformData["platform_ver"] = UIDevice.current.systemVersion
        return platformData
    }
    
    private func ko_collectDeviceRiskData(_ context: [String: Any]) -> [String: Any] {
        var deviceData: [String: Any] = [:]
        
        var sysinfo = utsname()
        uname(&sysinfo)
        let identifier = withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
        
        deviceData["model"] = identifier
        deviceData["device_id"] = KoApp.default.ko_uuid
        return deviceData
    }
    
    private func ko_collectUserRiskData(_ context: [String: Any]) -> [String: Any] {
        var userData: [String: Any] = [:]
        userData["user_id"] = KoApp.default.ko_userId
        return userData
    }
    
    private func ko_collectEnvironmentRiskData(_ context: [String: Any]) -> [String: Any] {
        var envData: [String: Any] = [:]
        envData["system_language"] = Locale.current.identifier
        envData["time_zone"] = TimeZone.current.identifier
        return envData
    }
    
    private func ko_prepareEncryptedRequest(url: String, parameters: [String: Any], key: String, completion: @escaping ([String: Any]) -> Void) {
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: key) else {
            let errorResponse = KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil)
            completion(["success": false, "error": errorResponse])
            return
        }
        
        guard let bodyString = String(data: encryptedData, encoding: .utf8) else {
            let errorResponse = KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil)
            completion(["success": false, "error": errorResponse])
            return
        }
        
        guard let requestURL = URL(string: url) else {
            let errorResponse = KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil)
            completion(["success": false, "error": errorResponse])
            return
        }
        
        var request = URLRequest(url: requestURL)
        request.httpMethod = "POST"
        request.httpBody = bodyString.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 10
        
        completion(["success": true, "request": request])
    }
    
    private func ko_performNetworkTask(request: URLRequest, encryptionKey: String, retryContext: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        let task = URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            guard let self = self else { return }
            
            let responseHandler: (Data?, URLResponse?, Error?) -> Void = { receivedData, receivedResponse, receivedError in
                if let networkError = receivedError {
                    self.ko_handleNetworkError(error: networkError, retryContext: retryContext, completion: completion)
                    return
                }
                
                guard let responseData = receivedData else {
                    let errorResponse = KoNetworkResponse(code: KoNetworkError.ko_responseError, msg: "response error", data: nil)
                    DispatchQueue.main.async {
                        completion(errorResponse)
                    }
                    return
                }
                
                self.ko_processResponseData(data: responseData, encryptionKey: encryptionKey, retryContext: retryContext, completion: completion)
            }
            
            responseHandler(data, response, error)
        }
        task.resume()
    }
    
    private func ko_handleNetworkError(error: Error, retryContext: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        guard let retryRemaining = retryContext["retryRemaining"] as? Int, retryRemaining > 1 else {
            let errorResponse = KoNetworkResponse(code: KoNetworkError.ko_networkError, msg: error.localizedDescription, data: nil)
            DispatchQueue.main.async {
                completion(errorResponse)
            }
            return
        }
        
        guard let url = retryContext["url"] as? String,
              let parameters = retryContext["parameters"] as? [String: Any],
              let encryptionKey = retryContext["encryptionKey"] as? String else {
            let errorResponse = KoNetworkResponse(code: KoNetworkError.ko_networkError, msg: error.localizedDescription, data: nil)
            DispatchQueue.main.async {
                completion(errorResponse)
            }
            return
        }
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
            self.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: retryRemaining - 1, completion: completion)
        }
    }
    
    private func ko_processResponseData(data: Data, encryptionKey: String, retryContext: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        guard let rawString = String(data: data, encoding: .utf8) else {
            let errorResponse = KoNetworkResponse(code: KoNetworkError.ko_responseError, msg: "response error", data: nil)
            DispatchQueue.main.async {
                completion(errorResponse)
            }
            return
        }
        
        let decryptedJSON = ko_encryption.ko_aesDecryptToJSON(string: rawString, key: encryptionKey)
        
        let validationResult = ko_validateDecryptedResponse(json: decryptedJSON)
        
        guard let resultType = validationResult["type"] as? String,
              let networkResponse = validationResult["response"] as? KoNetworkResponse else {
            let fallbackResponse = KoNetworkResponse(code: KoNetworkError.ko_decryptError, msg: "", data: nil)
            DispatchQueue.main.async {
                completion(fallbackResponse)
            }
            return
        }
        
        if resultType == "success" {
            DispatchQueue.main.async {
                completion(networkResponse)
            }
        } else if resultType == "needsRetry" {
            guard let retryRemaining = retryContext["retryRemaining"] as? Int, retryRemaining > 1,
                  let url = retryContext["url"] as? String,
                  let parameters = retryContext["parameters"] as? [String: Any] else {
                DispatchQueue.main.async {
                    completion(networkResponse)
                }
                return
            }
            
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                self.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: retryRemaining - 1, completion: completion)
            }
        } else {
            DispatchQueue.main.async {
                completion(networkResponse)
            }
        }
    }
    
    private func ko_validateDecryptedResponse(json: [String: Any]?) -> [String: Any] {
        var result: [String: Any] = [:]
        
        guard let validJson = json else {
            let response = KoNetworkResponse(code: KoNetworkError.ko_decryptError, msg: "", data: nil)
            result["type"] = "needsRetry"
            result["response"] = response
            return result
        }
        
        guard let code = validJson["code"] as? Int else {
            let response = KoNetworkResponse(code: KoNetworkError.ko_decryptError, msg: (validJson["msg"] as? String) ?? "", data: validJson["data"])
            result["type"] = "needsRetry"
            result["response"] = response
            return result
        }
        
        if code == 0 {
            let response = KoNetworkResponse(code: code, msg: (validJson["msg"] as? String) ?? "", data: validJson["data"])
            result["type"] = "success"
            result["response"] = response
            return result
        } else {
            let response = KoNetworkResponse(code: code, msg: (validJson["msg"] as? String) ?? "", data: validJson["data"])
            result["type"] = "needsRetry"
            result["response"] = response
            return result
        }
    }
}
