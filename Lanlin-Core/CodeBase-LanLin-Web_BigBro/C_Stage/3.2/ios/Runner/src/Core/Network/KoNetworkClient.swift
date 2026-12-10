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
        let isAbsoluteURL = url.hasPrefix("http")
        let needsBaseURL = !isAbsoluteURL
        
        var finalURL = url
        if needsBaseURL {
            let isLogEndpoint = url.contains(KoApp.default.ko_logLiveChat)
            let baseServerURL = isLogEndpoint ? KoApp.default.ko_log : KoApp.default.ko_app
            var urlBuilder = baseServerURL
            urlBuilder.append(url)
            finalURL = urlBuilder
        }
        
        let isConfigEndpoint = url.contains(KoApp.default.ko_getConfig)
        var encryptionKey = KoApp.default.ko_encKey
        if isConfigEndpoint {
            if let parsedURL = URL(string: finalURL), let hostName = parsedURL.host {
                encryptionKey = hostName
            }
        }
        
        var requestPayload = parameters ?? [:]
        let httpHeaders = ko_buildHeaders()
        requestPayload["http_headers"] = httpHeaders
        
        ko_executeRequest(url: finalURL, parameters: requestPayload, encryptionKey: encryptionKey, retryRemaining: ko_retryCount, completion: completion)
    }
    
    /// 构建HTTP请求头
    public func ko_buildHeaders() -> [String: String] {
        var systemInfo = utsname()
        uname(&systemInfo)
        
        var deviceModel = ""
        withUnsafePointer(to: &systemInfo.machine) { ptr in
            ptr.withMemoryRebound(to: Int8.self, capacity: 1) { charPtr in
                deviceModel = String(cString: charPtr)
            }
        }
        
        let currentLocale = Locale.current
        let languageCode = currentLocale.languageCode ?? "en"
        let regionCode = currentLocale.regionCode ?? "en"
        let localeIdentifier = currentLocale.identifier
        let timezoneIdentifier = TimeZone.current.identifier
        
        var headerCollection = [String: String]()
        
        headerCollection["device-id"] = KoApp.default.ko_uuid
        headerCollection["model"] = deviceModel
        headerCollection["platform"] = "iOS"
        headerCollection["platform_ver"] = UIDevice.current.systemVersion
        
        if let bundleVersion = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String {
            headerCollection["ver"] = bundleVersion
        } else {
            headerCollection["ver"] = ""
        }
        
        headerCollection["pkg"] = KoApp.default.ko_pkg
        headerCollection["is_anchor"] = "false"
        headerCollection["sec_ver"] = "0"
        headerCollection["lang"] = languageCode
        headerCollection["sys_lan"] = languageCode
        headerCollection["device_lang"] = languageCode
        headerCollection["device_country"] = regionCode
        headerCollection["system_language"] = localeIdentifier
        headerCollection["time_zone"] = timezoneIdentifier
        
        let authToken = KoApp.default.ko_token
        if authToken.isEmpty == false {
            var authValue = "Bearer "
            authValue.append(authToken)
            headerCollection["Authorization"] = authValue
            headerCollection["user_id"] = KoApp.default.ko_userId
        }
        
        let sdkType = KoApp.default.ko_attribution_sdk
        headerCollection["attribution_sdk"] = sdkType
        
        var sdkVersionValue: String
        switch sdkType {
        case "AF":
            sdkVersionValue = KoApp.default.ko_afVersion ?? ""
        default:
            sdkVersionValue = KoApp.default.ko_ajVersion ?? ""
        }
        headerCollection["attribution_sdk_ver"] = sdkVersionValue
        
        let riskControlCode = KoApp.default.ko_rc_area_code
        if riskControlCode.isEmpty == false {
            headerCollection["rc_type"] = riskControlCode
        }
        
        return headerCollection
    }
    
    /// 构建风控参数
    public func ko_buildRiskParameters() -> [String: Any] {
        var parametersMap = [String: Any]()
        
        parametersMap["platform"] = "iOS"
        
        let systemVersion = UIDevice.current.systemVersion
        parametersMap["platform_ver"] = systemVersion
        
        let packageName = KoApp.default.ko_pkg
        parametersMap["pkg"] = packageName
        
        var appVersion = ""
        if let versionString = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String {
            appVersion = versionString
        }
        parametersMap["ver"] = appVersion
        
        var hardwareInfo = utsname()
        uname(&hardwareInfo)
        var modelName = ""
        withUnsafePointer(to: &hardwareInfo.machine) { machinePtr in
            machinePtr.withMemoryRebound(to: CChar.self, capacity: 1) { cCharPtr in
                modelName = String(cString: cCharPtr)
            }
        }
        parametersMap["model"] = modelName
        
        let deviceIdentifier = KoApp.default.ko_uuid
        parametersMap["device_id"] = deviceIdentifier
        
        let userIdentifier = KoApp.default.ko_userId
        parametersMap["user_id"] = userIdentifier
        
        let systemLanguage = Locale.current.identifier
        parametersMap["system_language"] = systemLanguage
        
        let timezoneInfo = TimeZone.current.identifier
        parametersMap["time_zone"] = timezoneInfo
        
        return parametersMap
    }
    
    // MARK: - Private Methods
    
    /// 执行实际的网络请求
    private func ko_executeRequest(url: String, parameters: [String: Any], encryptionKey: String, retryRemaining: Int, completion: @escaping (KoNetworkResponse) -> Void) {
        
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: encryptionKey) else {
            let errorCode = -100
            let errorResponse = KoNetworkResponse(code: errorCode, msg: "encrypt error", data: nil)
            DispatchQueue.main.async {
                completion(errorResponse)
            }
            return
        }
        
        guard let encryptedString = String(data: encryptedData, encoding: .utf8) else {
            let errorCode = -100
            let errorResponse = KoNetworkResponse(code: errorCode, msg: "encrypt error", data: nil)
            DispatchQueue.main.async {
                completion(errorResponse)
            }
            return
        }
        
        guard let targetURL = URL(string: url) else {
            let errorCode = -100
            let errorResponse = KoNetworkResponse(code: errorCode, msg: "encrypt error", data: nil)
            DispatchQueue.main.async {
                completion(errorResponse)
            }
            return
        }
        
        var urlRequest = URLRequest(url: targetURL)
        urlRequest.httpMethod = "POST"
        urlRequest.timeoutInterval = 10
        
        let requestBody = encryptedString.data(using: .utf8)
        urlRequest.httpBody = requestBody
        
        let contentTypeKey = "Content-Type"
        let contentTypeValue = "application/json"
        urlRequest.setValue(contentTypeValue, forHTTPHeaderField: contentTypeKey)
        
        let sessionTask = URLSession.shared.dataTask(with: urlRequest) { [weak self] data, _, error in
            guard let self = self else { return }
            
            if let requestError = error {
                let hasRetryChance = retryRemaining > 1
                if hasRetryChance {
                    let retryDelay = DispatchTime.now() + 1
                    DispatchQueue.main.asyncAfter(deadline: retryDelay) { [weak self] in
                        let nextRetryCount = retryRemaining - 1
                        self?.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: nextRetryCount, completion: completion)
                    }
                } else {
                    let errorMsg = requestError.localizedDescription
                    let networkErrorCode = -101
                    let failureResponse = KoNetworkResponse(code: networkErrorCode, msg: errorMsg, data: nil)
                    DispatchQueue.main.async {
                        completion(failureResponse)
                    }
                }
                return
            }
            
            guard let responseData = data else {
                let responseErrorCode = -102
                let errorResponse = KoNetworkResponse(code: responseErrorCode, msg: "response error", data: nil)
                DispatchQueue.main.async {
                    completion(errorResponse)
                }
                return
            }
            
            guard let responseString = String(data: responseData, encoding: .utf8) else {
                let responseErrorCode = -102
                let errorResponse = KoNetworkResponse(code: responseErrorCode, msg: "response error", data: nil)
                DispatchQueue.main.async {
                    completion(errorResponse)
                }
                return
            }
            
            let decryptedJSON = self.ko_encryption.ko_aesDecryptToJSON(string: responseString, key: encryptionKey)
            
            guard let jsonDict = decryptedJSON else {
                let canRetry = retryRemaining > 1
                if canRetry {
                    let retryDelay = DispatchTime.now() + 1
                    DispatchQueue.main.asyncAfter(deadline: retryDelay) { [weak self] in
                        let nextRetryCount = retryRemaining - 1
                        self?.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: nextRetryCount, completion: completion)
                    }
                } else {
                    let decryptErrorCode = -103
                    let errorResponse = KoNetworkResponse(code: decryptErrorCode, msg: "", data: nil)
                    DispatchQueue.main.async {
                        completion(errorResponse)
                    }
                }
                return
            }
            
            var statusCode = -103
            if let codeValue = jsonDict["code"] as? Int {
                statusCode = codeValue
            }
            
            var messageText = ""
            if let msgValue = jsonDict["msg"] as? String {
                messageText = msgValue
            }
            
            let dataPayload = jsonDict["data"]
            
            let isSuccess = statusCode == 0
            if isSuccess {
                let successResponse = KoNetworkResponse(code: statusCode, msg: messageText, data: dataPayload)
                DispatchQueue.main.async {
                    completion(successResponse)
                }
            } else {
                let canRetryAgain = retryRemaining > 1
                if canRetryAgain {
                    let retryDelay = DispatchTime.now() + 1
                    DispatchQueue.main.asyncAfter(deadline: retryDelay) { [weak self] in
                        let nextRetryCount = retryRemaining - 1
                        self?.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: nextRetryCount, completion: completion)
                    }
                } else {
                    let failureResponse = KoNetworkResponse(code: statusCode, msg: messageText, data: dataPayload)
                    DispatchQueue.main.async {
                        completion(failureResponse)
                    }
                }
            }
        }
        
        sessionTask.resume()
    }
}
