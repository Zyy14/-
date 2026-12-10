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
    }
    
    /// 构建HTTP请求头
    public func ko_buildHeaders() -> [String: String] {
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
    }
    
    /// 构建风控参数
    public func ko_buildRiskParameters() -> [String: Any] {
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
    }
    
    // MARK: - Private Methods
    
    /// 执行实际的网络请求
    private func ko_executeRequest(url: String, parameters: [String: Any], encryptionKey: String, retryRemaining: Int, completion: @escaping (KoNetworkResponse) -> Void) {
        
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
    }
}
