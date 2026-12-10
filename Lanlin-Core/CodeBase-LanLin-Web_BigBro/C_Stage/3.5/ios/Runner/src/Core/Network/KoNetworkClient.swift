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
        
        
        let context = ko_prepareRequestContext(url: url, parameters: parameters)
        ko_executeRequest(url: context["url"] as! String,
                         parameters: context["params"] as! [String: Any],
                         encryptionKey: context["key"] as! String,
                         retryRemaining: ko_retryCount,
                         completion: completion)
    }
    
    /// 准备请求上下文
    private func ko_prepareRequestContext(url: String, parameters: [String: Any]?) -> [String: Any] {
        let resolvedURL = ko_resolveFullURL(url)
        let keyContext: [String: Any] = ["url": url, "fullURL": resolvedURL]
        let encKey = ko_selectEncryptionKey(keyContext)
        var params = parameters ?? [:]
        params["http_headers"] = ko_buildHeaders()
        return ["url": resolvedURL, "params": params, "key": encKey]
    }
    
    /// 解析完整URL
    private func ko_resolveFullURL(_ url: String) -> String {
        guard !url.hasPrefix("http") else {
            return url
        }
        let useLogBase = url.contains(KoApp.default.ko_logLiveChat)
        let baseURL = useLogBase ? KoApp.default.ko_log : KoApp.default.ko_app
        return baseURL + url
    }
    
    /// 选择加密密钥
    private func ko_selectEncryptionKey(_ context: [String: Any]) -> String {
        let url = context["url"] as? String ?? ""
        let fullURL = context["fullURL"] as? String ?? ""
        let isConfig = url.contains(KoApp.default.ko_getConfig)
        guard isConfig else {
            return KoApp.default.ko_encKey
        }
        return URL(string: fullURL)?.host ?? ""
    }
    
    /// 构建HTTP请求头
    public func ko_buildHeaders() -> [String: String] {
        
        
        let langCode = Locale.current.languageCode ?? "en"
        let machineId = ko_machineIdentifier()
        
        let headerBuilders: [(inout [String: String]) -> Void] = [
            { dict in
                dict["device-id"] = KoApp.default.ko_uuid
                dict["model"] = machineId
                dict["platform"] = "iOS"
                dict["platform_ver"] = UIDevice.current.systemVersion
            },
            { dict in
                dict["lang"] = langCode
                dict["sys_lan"] = langCode
                dict["device_lang"] = langCode
                dict["device_country"] = Locale.current.regionCode ?? "en"
                dict["time_zone"] = TimeZone.current.identifier
                dict["system_language"] = Locale.current.identifier
            },
            { dict in
                dict["is_anchor"] = "false"
                dict["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
                dict["pkg"] = KoApp.default.ko_pkg
                dict["sec_ver"] = "0"
            },
            { dict in
                let token = KoApp.default.ko_token
                guard !token.isEmpty else { return }
                dict["Authorization"] = "Bearer " + token
                dict["user_id"] = KoApp.default.ko_userId
            },
            { dict in
                let isAF = KoApp.default.ko_attribution_sdk == "AF"
                dict["attribution_sdk"] = isAF ? "AF" : "AJ"
                dict["attribution_sdk_ver"] = isAF ? (KoApp.default.ko_afVersion ?? "") : (KoApp.default.ko_ajVersion ?? "")
            },
            { dict in
                let areaCode = KoApp.default.ko_rc_area_code
                guard !areaCode.isEmpty else { return }
                dict["rc_type"] = areaCode
            }
        ]
        
        var result: [String: String] = [:]
        headerBuilders.forEach { $0(&result) }
        return result
    }
    
    /// 获取设备机器标识符
    private func ko_machineIdentifier() -> String {
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
    }
    
    /// 构建风控参数
    public func ko_buildRiskParameters() -> [String: Any] {
        
        
        let parameterProviders: [() -> (String, Any)] = [
            { ("platform", "iOS") },
            { ("pkg", KoApp.default.ko_pkg) },
            { ("ver", Bundle.main.infoDictionary!["CFBundleShortVersionString"] as? String ?? "") },
            { ("platform_ver", UIDevice.current.systemVersion) },
            { ("model", self.ko_machineIdentifier()) },
            { ("user_id", KoApp.default.ko_userId) },
            { ("device_id", KoApp.default.ko_uuid) },
            { ("system_language", Locale.current.identifier) },
            { ("time_zone", TimeZone.current.identifier) }
        ]
        
        return parameterProviders.reduce(into: [String: Any]()) { result, provider in
            let pair = provider()
            result[pair.0] = pair.1
        }
    }
    
    // MARK: - Private Methods
    
    /// 执行实际的网络请求
    private func ko_executeRequest(url: String, parameters: [String: Any], encryptionKey: String, retryRemaining: Int, completion: @escaping (KoNetworkResponse) -> Void) {
        
        
        let requestContext: [String: Any] = [
            "url": url,
            "params": parameters,
            "key": encryptionKey
        ]
        
        let requestResult = ko_buildURLRequest(requestContext)
        
        guard let request = requestResult else {
            ko_dispatchResponse(KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil), completion: completion)
            return
        }
        
        let taskContext: [String: Any] = [
            "url": url,
            "params": parameters,
            "key": encryptionKey,
            "remaining": retryRemaining,
            "completion": completion
        ]
        
        let task = URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            self?.ko_handleTaskCompletion(data: data, error: error, context: taskContext)
        }
        task.resume()
    }
    
    /// 构建URLRequest对象
    private func ko_buildURLRequest(_ context: [String: Any]) -> URLRequest? {
        let url = context["url"] as? String ?? ""
        let parameters = context["params"] as? [String: Any] ?? [:]
        let encryptionKey = context["key"] as? String ?? ""
        
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: encryptionKey),
              let bodyString = String(data: encryptedData, encoding: .utf8),
              let requestURL = URL(string: url) else {
            return nil
        }
        
        var request = URLRequest(url: requestURL)
        request.httpMethod = "POST"
        request.httpBody = bodyString.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 10
        return request
    }
    
    /// 处理网络任务完成
    private func ko_handleTaskCompletion(data: Data?, error: Error?, context: [String: Any]) {
        let url = context["url"] as! String
        let params = context["params"] as! [String: Any]
        let key = context["key"] as! String
        let remaining = context["remaining"] as! Int
        let completion = context["completion"] as! (KoNetworkResponse) -> Void
        
        let retryContext: [String: Any] = ["url": url, "params": params, "key": key, "remaining": remaining]
        
        if let e = error {
            guard remaining > 1 else {
                ko_dispatchResponse(KoNetworkResponse(code: KoNetworkError.ko_networkError, msg: e.localizedDescription, data: nil), completion: completion)
                return
            }
            ko_scheduleRetry(retryContext, completion: completion)
            return
        }
        
        guard let data = data, let rawString = String(data: data, encoding: .utf8) else {
            ko_dispatchResponse(KoNetworkResponse(code: KoNetworkError.ko_responseError, msg: "response error", data: nil), completion: completion)
            return
        }
        
        let decryptedJSON = ko_encryption.ko_aesDecryptToJSON(string: rawString, key: key)
        let code = decryptedJSON?["code"] as? Int
        let isSuccess = code == 0 && decryptedJSON != nil
        
        if isSuccess {
            let json = decryptedJSON!
            ko_dispatchResponse(KoNetworkResponse(code: code!, msg: (json["msg"] as? String) ?? "", data: json["data"]), completion: completion)
        } else if remaining > 1 {
            ko_scheduleRetry(retryContext, completion: completion)
        } else {
            let finalCode = decryptedJSON?["code"] as? Int ?? KoNetworkError.ko_decryptError
            let finalMsg = (decryptedJSON?["msg"] as? String) ?? ""
            ko_dispatchResponse(KoNetworkResponse(code: finalCode, msg: finalMsg, data: decryptedJSON?["data"]), completion: completion)
        }
    }
    
    /// 调度重试
    private func ko_scheduleRetry(_ context: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        let url = context["url"] as! String
        let params = context["params"] as! [String: Any]
        let key = context["key"] as! String
        let remaining = context["remaining"] as! Int
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
            self?.ko_executeRequest(url: url, parameters: params, encryptionKey: key, retryRemaining: remaining - 1, completion: completion)
        }
    }
    
    /// 分发响应到主线程
    private func ko_dispatchResponse(_ response: KoNetworkResponse, completion: @escaping (KoNetworkResponse) -> Void) {
        DispatchQueue.main.async {
            completion(response)
        }
    }
}
