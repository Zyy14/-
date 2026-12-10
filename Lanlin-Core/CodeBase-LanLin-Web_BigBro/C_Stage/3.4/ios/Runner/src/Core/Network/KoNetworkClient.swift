//
//  KoNetworkClient.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 网络请求客户端
public class KoNetworkClient {
    
    // MARK: - Properties
    private lazy var ko_encryption: KoEncryption = {
        return KoDependencyContainer.default.ko_encryption
    }()
    private let ko_retryCount: Int = 3
    
    // MARK: - Public Methods
    
    /// 执行POST请求
    public func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoNetworkResponse) -> Void) {
        let fullURL = resolveFullURL(from: url)
        let encryptionKey = resolveEncryptionKey(url: url, fullURL: fullURL)
        var params = parameters ?? [:]
        params["http_headers"] = ko_buildHeaders()
        ko_executeRequest(url: fullURL, parameters: params, encryptionKey: encryptionKey, retryRemaining: ko_retryCount, completion: completion)
    }
    
    /// 构建HTTP请求头
    public func ko_buildHeaders() -> [String: String] {
        var headers = buildBaseHeaders()
        appendAuthHeaders(into: &headers)
        appendAttributionHeaders(into: &headers)
        appendRcHeader(into: &headers)
        return headers
    }
    
    /// 构建风控参数
    public func ko_buildRiskParameters() -> [String: Any] {
        var map: [String: Any] = [:]
        map["platform"] = "iOS"
        map["pkg"] = KoApp.default.ko_pkg
        map["ver"] = Bundle.main.infoDictionary!["CFBundleShortVersionString"] as? String ?? ""
        map["platform_ver"] = UIDevice.current.systemVersion
        map["model"] = deviceIdentifier()
        map["user_id"] = KoApp.default.ko_userId
        map["device_id"] = KoApp.default.ko_uuid
        map["system_language"] = Locale.current.identifier
        map["time_zone"] = TimeZone.current.identifier
        return map
    }
    
    // MARK: - Private Methods
    
    private func resolveFullURL(from url: String) -> String {
        if url.hasPrefix("http") {
            return url
        }
        let baseURL = url.contains(KoApp.default.ko_logLiveChat) ? KoApp.default.ko_log : KoApp.default.ko_app
        return String(format: "%@%@", baseURL, url)
    }
    
    private func resolveEncryptionKey(url: String, fullURL: String) -> String {
        let isConfig = url.contains(KoApp.default.ko_getConfig)
        if isConfig {
            return URL(string: fullURL)?.host ?? ""
        }
        return KoApp.default.ko_encKey
    }
    
    private func deviceIdentifier() -> String {
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
    }
    
    private func buildBaseHeaders() -> [String: String] {
        var headers: [String: String] = [:]
        headers["device-id"] = KoApp.default.ko_uuid
        headers["model"] = deviceIdentifier()
        let lang = Locale.current.languageCode ?? "en"
        headers["lang"] = lang
        headers["sys_lan"] = lang
        headers["is_anchor"] = "false"
        headers["platform"] = "iOS"
        headers["ver"] = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
        headers["pkg"] = KoApp.default.ko_pkg
        headers["time_zone"] = TimeZone.current.identifier
        headers["device_lang"] = lang
        headers["device_country"] = (Locale.current.regionCode ?? "en")
        headers["platform_ver"] = UIDevice.current.systemVersion
        headers["system_language"] = Locale.current.identifier
        headers["sec_ver"] = "0"
        return headers
    }
    
    private func appendAuthHeaders(into headers: inout [String: String]) {
        if KoApp.default.ko_token.isEmpty { return }
        headers["Authorization"] = String(format: "Bearer %@", KoApp.default.ko_token)
        headers["user_id"] = KoApp.default.ko_userId
    }
    
    private func appendAttributionHeaders(into headers: inout [String: String]) {
        if KoApp.default.ko_attribution_sdk == "AF" {
            headers["attribution_sdk"] = "AF"
            headers["attribution_sdk_ver"] = KoApp.default.ko_afVersion ?? ""
        } else {
            headers["attribution_sdk"] = "AJ"
            headers["attribution_sdk_ver"] = KoApp.default.ko_ajVersion ?? ""
        }
    }
    
    private func appendRcHeader(into headers: inout [String: String]) {
        if KoApp.default.ko_rc_area_code.isEmpty { return }
        headers["rc_type"] = KoApp.default.ko_rc_area_code
    }
    
    private func makeResponse(code: Int, msg: String, data: Any?) -> KoNetworkResponse {
        let response = KoNetworkResponse()
        response.ko_code = code
        response.ko_msg = msg
        response.ko_data = data
        return response
    }
    
    private func deliverOnMain(response: KoNetworkResponse, completion: @escaping (KoNetworkResponse) -> Void) {
        DispatchQueue.main.async {
            completion(response)
        }
    }
    
    /// 执行实际的网络请求
    private func ko_executeRequest(url: String, parameters: [String: Any], encryptionKey: String, retryRemaining: Int, completion: @escaping (KoNetworkResponse) -> Void) {
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: encryptionKey),
              let bodyString = String(data: encryptedData, encoding: .utf8),
              let requestURL = URL(string: url) else {
            deliverOnMain(response: makeResponse(code: -1, msg: "encrypt error", data: nil), completion: completion)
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
                    self.deliverOnMain(response: self.makeResponse(code: -1, msg: e.localizedDescription, data: nil), completion: completion)
                }
                return
            }
            
            guard let data = data,
                  let rawString = String(data: data, encoding: .utf8) else {
                self.deliverOnMain(response: self.makeResponse(code: -1, msg: "response error", data: nil), completion: completion)
                return
            }
            
            let decryptedJSON = self.ko_encryption.ko_aesDecryptToJSON(string: rawString, key: encryptionKey)
            let code = decryptedJSON?["code"] as? Int
            
            if let code = code, code == 0, let json = decryptedJSON {
                self.deliverOnMain(response: self.makeResponse(code: code, msg: (json["msg"] as? String) ?? "", data: json["data"]), completion: completion)
            } else if retryRemaining > 1 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                    self.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: retryRemaining - 1, completion: completion)
                }
            } else {
                let fallbackCode = decryptedJSON?["code"] as? Int ?? -1
                let fallbackMsg = decryptedJSON?["msg"] as? String ?? ""
                self.deliverOnMain(response: self.makeResponse(code: fallbackCode, msg: fallbackMsg, data: decryptedJSON?["data"]), completion: completion)
            }
        }
        task.resume()
    }
}
