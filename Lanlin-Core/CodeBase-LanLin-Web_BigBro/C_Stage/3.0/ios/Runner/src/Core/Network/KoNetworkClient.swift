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
        let configuration = ko_assembleRequestConfiguration(rawURL: url, inputParams: parameters)
        ko_executeRequest(url: configuration.finalURL, parameters: configuration.enrichedParams, encryptionKey: configuration.encKey, retryRemaining: ko_retryCount, completion: completion)
    }
    
    /// Strategy: Assemble request configuration using builder pattern
    private func ko_assembleRequestConfiguration(rawURL: String, inputParams: [String: Any]?) -> (finalURL: String, enrichedParams: [String: Any], encKey: String) {
        let urlStrategy = ko_determineURLStrategy(path: rawURL)
        let constructedURL = ko_applyURLStrategy(strategy: urlStrategy, path: rawURL)
        
        let keyStrategy = ko_determineEncryptionKeyStrategy(url: constructedURL)
        let selectedKey = ko_applyKeyStrategy(strategy: keyStrategy, url: constructedURL)
        
        let headerCollection = ko_buildHeaders()
        var enrichedParameters = inputParams ?? [:]
        enrichedParameters["http_headers"] = headerCollection
        
        return (finalURL: constructedURL, enrichedParams: enrichedParameters, encKey: selectedKey)
    }
    
    /// Determine URL construction strategy
    private func ko_determineURLStrategy(path: String) -> String {
        if path.hasPrefix("http") {
            return "complete"
        } else if path.contains(KoApp.default.ko_logLiveChat) {
            return "log"
        } else {
            return "app"
        }
    }
    
    /// Apply URL strategy to construct final URL
    private func ko_applyURLStrategy(strategy: String, path: String) -> String {
        switch strategy {
        case "complete":
            return path
        case "log":
            return String(format: "%@%@", KoApp.default.ko_log, path)
        case "app":
            return String(format: "%@%@", KoApp.default.ko_app, path)
        default:
            return path
        }
    }
    
    /// Determine encryption key strategy
    private func ko_determineEncryptionKeyStrategy(url: String) -> String {
        return url.contains(KoApp.default.ko_getConfig) ? "config" : "default"
    }
    
    /// Apply key strategy to get encryption key
    private func ko_applyKeyStrategy(strategy: String, url: String) -> String {
        if strategy == "config" {
            if let urlObject = URL(string: url), let hostname = urlObject.host {
                return hostname
            }
            return ""
        } else {
            return KoApp.default.ko_encKey
        }
    }
    
    /// 构建HTTP请求头
    
    public func ko_buildHeaders() -> [String: String] {
        let componentCollectors: [(type: String, collector: () -> [String: String])] = [
            (type: "device", collector: ko_collectDeviceHeaders),
            (type: "locale", collector: ko_collectLocaleHeaders),
            (type: "app", collector: ko_collectAppHeaders),
            (type: "auth", collector: ko_collectAuthHeaders),
            (type: "attribution", collector: ko_collectAttributionHeaders),
            (type: "risk", collector: ko_collectRiskHeaders)
        ]
        
        return ko_mergeHeaderComponents(collectors: componentCollectors)
    }
    
    /// Factory: Collect device-related headers
    private func ko_collectDeviceHeaders() -> [String: String] {
        let machineIdentifier = ko_extractMachineIdentifier()
        return [
            "device-id": KoApp.default.ko_uuid,
            "model": machineIdentifier,
            "platform": "iOS",
            "platform_ver": UIDevice.current.systemVersion
        ]
    }
    
    /// Factory: Collect locale-related headers
    private func ko_collectLocaleHeaders() -> [String: String] {
        let languageCode = Locale.current.languageCode ?? "en"
        let regionCode = Locale.current.regionCode ?? "en"
        let localeIdentifier = Locale.current.identifier
        let zoneIdentifier = TimeZone.current.identifier
        
        return [
            "lang": languageCode,
            "sys_lan": languageCode,
            "device_lang": languageCode,
            "device_country": regionCode,
            "system_language": localeIdentifier,
            "time_zone": zoneIdentifier
        ]
    }
    
    /// Factory: Collect app-related headers
    private func ko_collectAppHeaders() -> [String: String] {
        let versionString = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        return [
            "ver": versionString,
            "pkg": KoApp.default.ko_pkg,
            "is_anchor": "false",
            "sec_ver": "0"
        ]
    }
    
    /// Factory: Collect authentication headers
    private func ko_collectAuthHeaders() -> [String: String] {
        guard !KoApp.default.ko_token.isEmpty else {
            return [:]
        }
        
        let bearerToken = String(format: "Bearer %@", KoApp.default.ko_token)
        return [
            "Authorization": bearerToken,
            "user_id": KoApp.default.ko_userId
        ]
    }
    
    /// Factory: Collect attribution SDK headers
    private func ko_collectAttributionHeaders() -> [String: String] {
        let sdkType = KoApp.default.ko_attribution_sdk
        let versionValue: String
        
        if sdkType == "AF" {
            versionValue = KoApp.default.ko_afVersion ?? ""
        } else {
            versionValue = KoApp.default.ko_ajVersion ?? ""
        }
        
        return [
            "attribution_sdk": sdkType.isEmpty ? "AJ" : sdkType,
            "attribution_sdk_ver": versionValue
        ]
    }
    
    /// Factory: Collect risk control headers
    private func ko_collectRiskHeaders() -> [String: String] {
        let areaCode = KoApp.default.ko_rc_area_code
        guard !areaCode.isEmpty else {
            return [:]
        }
        return ["rc_type": areaCode]
    }
    
    /// Command: Merge all header components
    private func ko_mergeHeaderComponents(collectors: [(type: String, collector: () -> [String: String])]) -> [String: String] {
        var accumulated = [String: String]()
        for item in collectors {
            let component = item.collector()
            for (key, value) in component {
                accumulated[key] = value
            }
        }
        return accumulated
    }
    
    /// Extract machine identifier from system info
    private func ko_extractMachineIdentifier() -> String {
        var systemInfo = utsname()
        uname(&systemInfo)
        let machineString = withUnsafeBytes(of: &systemInfo.machine) { bytes in
            return String(cString: bytes.bindMemory(to: CChar.self).baseAddress!)
        }
        return machineString
    }
    
    /// 构建风控参数
    
    public func ko_buildRiskParameters() -> [String: Any] {
        let pipelineStages: [(stageName: String, transform: ([String: Any]) -> [String: Any])] = [
            (stageName: "platform", transform: ko_injectPlatformData),
            (stageName: "application", transform: ko_injectApplicationData),
            (stageName: "device", transform: ko_injectDeviceData),
            (stageName: "identity", transform: ko_injectIdentityData),
            (stageName: "locale", transform: ko_injectLocaleData)
        ]
        
        return ko_executePipeline(stages: pipelineStages, initialData: [:])
    }
    
    /// Pipeline stage: Inject platform data
    private func ko_injectPlatformData(context: [String: Any]) -> [String: Any] {
        var updated = context
        updated["platform"] = "iOS"
        updated["platform_ver"] = UIDevice.current.systemVersion
        return updated
    }
    
    /// Pipeline stage: Inject application data
    private func ko_injectApplicationData(context: [String: Any]) -> [String: Any] {
        var updated = context
        updated["pkg"] = KoApp.default.ko_pkg
        
        if let bundleInfo = Bundle.main.infoDictionary,
           let versionString = bundleInfo["CFBundleShortVersionString"] as? String {
            updated["ver"] = versionString
        } else {
            updated["ver"] = ""
        }
        
        return updated
    }
    
    /// Pipeline stage: Inject device data
    private func ko_injectDeviceData(context: [String: Any]) -> [String: Any] {
        var updated = context
        let machineId = ko_extractMachineIdentifier()
        updated["model"] = machineId
        updated["device_id"] = KoApp.default.ko_uuid
        return updated
    }
    
    /// Pipeline stage: Inject identity data
    private func ko_injectIdentityData(context: [String: Any]) -> [String: Any] {
        var updated = context
        updated["user_id"] = KoApp.default.ko_userId
        return updated
    }
    
    /// Pipeline stage: Inject locale data
    private func ko_injectLocaleData(context: [String: Any]) -> [String: Any] {
        var updated = context
        updated["system_language"] = Locale.current.identifier
        updated["time_zone"] = TimeZone.current.identifier
        return updated
    }
    
    /// Execute data transformation pipeline
    private func ko_executePipeline(stages: [(stageName: String, transform: ([String: Any]) -> [String: Any])], initialData: [String: Any]) -> [String: Any] {
        var currentData = initialData
        for stage in stages {
            currentData = stage.transform(currentData)
        }
        return currentData
    }
    
    // MARK: - Private Methods
    
    /// 执行实际的网络请求
    
    private func ko_executeRequest(url: String, parameters: [String: Any], encryptionKey: String, retryRemaining: Int, completion: @escaping (KoNetworkResponse) -> Void) {
        let encryptionResult = ko_performEncryptionPhase(params: parameters, key: encryptionKey)
        
        switch encryptionResult.status {
        case "failure":
            ko_dispatchResponse(response: encryptionResult.errorResponse!, completion: completion)
            return
        case "success":
            break
        default:
            return
        }
        
        let requestBuildResult = ko_performRequestBuildPhase(url: url, encryptedBody: encryptionResult.encryptedBody!)
        
        switch requestBuildResult.status {
        case "failure":
            ko_dispatchResponse(response: requestBuildResult.errorResponse!, completion: completion)
            return
        case "success":
            break
        default:
            return
        }
        
        let networkContext: [String: Any] = [
            "url": url,
            "parameters": parameters,
            "encryptionKey": encryptionKey,
            "retryRemaining": retryRemaining,
            "completion": completion
        ]
        ko_performNetworkPhase(request: requestBuildResult.request!, context: networkContext)
    }
    
    /// State machine phase: Encryption
    private func ko_performEncryptionPhase(params: [String: Any], key: String) -> (status: String, encryptedBody: String?, errorResponse: KoNetworkResponse?) {
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: params, key: key) else {
            let errorResp = KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil)
            return (status: "failure", encryptedBody: nil, errorResponse: errorResp)
        }
        
        guard let bodyText = String(data: encryptedData, encoding: .utf8) else {
            let errorResp = KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil)
            return (status: "failure", encryptedBody: nil, errorResponse: errorResp)
        }
        
        return (status: "success", encryptedBody: bodyText, errorResponse: nil)
    }
    
    /// State machine phase: Request building
    private func ko_performRequestBuildPhase(url: String, encryptedBody: String) -> (status: String, request: URLRequest?, errorResponse: KoNetworkResponse?) {
        guard let urlObject = URL(string: url) else {
            let errorResp = KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil)
            return (status: "failure", request: nil, errorResponse: errorResp)
        }
        
        var urlRequest = URLRequest(url: urlObject)
        urlRequest.httpMethod = "POST"
        urlRequest.httpBody = encryptedBody.data(using: .utf8)
        urlRequest.setValue("application/json", forHTTPHeaderField: "Content-Type")
        urlRequest.timeoutInterval = 10
        
        return (status: "success", request: urlRequest, errorResponse: nil)
    }
    
    /// State machine phase: Network execution
    private func ko_performNetworkPhase(request: URLRequest, context: [String: Any]) {
        let sessionAdapter = ko_createSessionAdapter()
        
        sessionAdapter.execute(request: request) { [weak self] (dataResult: Data?, errorResult: Error?) in
            guard let self = self else { return }
            
            let responseContext: [String: Any] = [
                "data": dataResult as Any,
                "error": errorResult as Any,
                "encryptionKey": context["encryptionKey"] as! String
            ]
            let processingResult = self.ko_processNetworkResult(responseContext: responseContext)
            
            self.ko_handleProcessingResult(result: processingResult, context: context)
        }
    }
    
    /// Adapter pattern: Create URLSession adapter
    private func ko_createSessionAdapter() -> KoURLSessionAdapter {
        return KoURLSessionAdapter(session: URLSession.shared)
    }
    
    /// Process network result into intermediate state
    private func ko_processNetworkResult(responseContext: [String: Any]) -> (state: String, response: KoNetworkResponse?, shouldRetry: Bool) {
        let dataResult = responseContext["data"] as? Data
        let errorResult = responseContext["error"] as? Error
        let encryptionKey = responseContext["encryptionKey"] as! String
        
        if let networkError = errorResult {
            let errorMsg = networkError.localizedDescription
            let errorResp = KoNetworkResponse(code: KoNetworkError.ko_networkError, msg: errorMsg, data: nil)
            return (state: "network_error", response: errorResp, shouldRetry: true)
        }
        
        guard let responseData = dataResult else {
            let errorResp = KoNetworkResponse(code: KoNetworkError.ko_responseError, msg: "response error", data: nil)
            return (state: "response_error", response: errorResp, shouldRetry: false)
        }
        
        guard let rawText = String(data: responseData, encoding: .utf8) else {
            let errorResp = KoNetworkResponse(code: KoNetworkError.ko_responseError, msg: "response error", data: nil)
            return (state: "response_error", response: errorResp, shouldRetry: false)
        }
        
        let decryptionResult = ko_performDecryptionPhase(rawText: rawText, key: encryptionKey)
        
        return decryptionResult
    }
    
    /// State machine phase: Decryption and validation
    private func ko_performDecryptionPhase(rawText: String, key: String) -> (state: String, response: KoNetworkResponse?, shouldRetry: Bool) {
        guard let jsonData = ko_encryption.ko_aesDecryptToJSON(string: rawText, key: key) else {
            let errorResp = KoNetworkResponse(code: KoNetworkError.ko_decryptError, msg: "", data: nil)
            return (state: "decrypt_error", response: errorResp, shouldRetry: true)
        }
        
        let responseCode = jsonData["code"] as? Int
        
        if let code = responseCode, code == 0 {
            let messageText = jsonData["msg"] as? String ?? ""
            let dataPayload = jsonData["data"]
            let successResp = KoNetworkResponse(code: code, msg: messageText, data: dataPayload)
            return (state: "success", response: successResp, shouldRetry: false)
        } else {
            let code = responseCode ?? KoNetworkError.ko_decryptError
            let messageText = jsonData["msg"] as? String ?? ""
            let dataPayload = jsonData["data"]
            let failureResp = KoNetworkResponse(code: code, msg: messageText, data: dataPayload)
            return (state: "business_error", response: failureResp, shouldRetry: true)
        }
    }
    
    /// Handle processing result with retry logic
    private func ko_handleProcessingResult(result: (state: String, response: KoNetworkResponse?, shouldRetry: Bool), context: [String: Any]) {
        let retryRemaining = context["retryRemaining"] as! Int
        let shouldAttemptRetry = result.shouldRetry && retryRemaining > 1
        
        if result.state == "success" || !shouldAttemptRetry {
            if let finalResponse = result.response {
                let completion = context["completion"] as! (KoNetworkResponse) -> Void
                ko_dispatchResponse(response: finalResponse, completion: completion)
            }
        } else {
            ko_scheduleRetry(context: context)
        }
    }
    
    /// Schedule retry after delay
    private func ko_scheduleRetry(context: [String: Any]) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
            guard let self = self else { return }
            let url = context["url"] as! String
            let parameters = context["parameters"] as! [String: Any]
            let encryptionKey = context["encryptionKey"] as! String
            let retryRemaining = context["retryRemaining"] as! Int
            let completion = context["completion"] as! (KoNetworkResponse) -> Void
            self.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: retryRemaining - 1, completion: completion)
        }
    }
    
    /// Dispatch response on main thread
    private func ko_dispatchResponse(response: KoNetworkResponse, completion: @escaping (KoNetworkResponse) -> Void) {
        DispatchQueue.main.async {
            completion(response)
        }
    }
}

/// Adapter for URLSession
private class KoURLSessionAdapter {
    private let session: URLSession
    
    init(session: URLSession) {
        self.session = session
    }
    
    func execute(request: URLRequest, completion: @escaping (Data?, Error?) -> Void) {
        let task = session.dataTask(with: request) { data, _, error in
            completion(data, error)
        }
        task.resume()
    }
}
