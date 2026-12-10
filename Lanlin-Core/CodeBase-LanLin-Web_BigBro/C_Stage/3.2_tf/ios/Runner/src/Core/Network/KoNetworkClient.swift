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
        let fullURL = ko_resolveFullURL(raw: url)
        let encryptionKey = ko_resolveEncryptionKey(url: url, fullURL: fullURL)
        var params = parameters ?? [:]
        params["http_headers"] = ko_buildHeaders()
        ko_executeRequest(url: fullURL, parameters: params, encryptionKey: encryptionKey, retryRemaining: ko_retryCount, completion: completion)
    }
    
    /// 构建HTTP请求头
    public func ko_buildHeaders() -> [String: String] {
        let phase1 = ko_buildHeadersPhase1()
        return ko_buildHeadersPhase2(phase1: phase1)
    }
    
    /// 构建风控参数
    public func ko_buildRiskParameters() -> [String: Any] {
        let identifier = ko_deviceIdentifier()
        var map = Dictionary<String, Any>()
        map["platform"] = "iOS"
        map["pkg"] = KoApp.default.ko_pkg
        var verVal = ""
        if let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String { verVal = v }
        map["ver"] = verVal
        map["platform_ver"] = UIDevice.current.systemVersion
        map["model"] = identifier
        map["user_id"] = KoApp.default.ko_userId
        map["device_id"] = KoApp.default.ko_uuid
        map["system_language"] = Locale.current.identifier
        map["time_zone"] = TimeZone.current.identifier
        return map
    }
    
    private func ko_deviceIdentifier() -> String {
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
    }
    
    private func ko_resolveFullURL(raw: String) -> String {
        if raw.hasPrefix("http") { return raw }
        let baseURL = raw.contains(KoApp.default.ko_logLiveChat) ? KoApp.default.ko_log : KoApp.default.ko_app
        return baseURL + raw
    }
    
    private func ko_resolveEncryptionKey(url: String, fullURL: String) -> String {
        let isConfig = url.contains(KoApp.default.ko_getConfig)
        if isConfig {
            if let u = URL(string: fullURL), let h = u.host { return h }
            return ""
        }
        return KoApp.default.ko_encKey
    }
    
    private func ko_buildHeadersPhase1() -> [String: String] {
        let identifier = ko_deviceIdentifier()
        var headers = Dictionary<String, String>()
        headers["device-id"] = KoApp.default.ko_uuid
        headers["model"] = identifier
        var langVal = "en"
        if let l = Locale.current.languageCode { langVal = l }
        headers["lang"] = langVal
        headers["sys_lan"] = langVal
        headers["is_anchor"] = "false"
        headers["platform"] = "iOS"
        var verVal = ""
        if let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String { verVal = v }
        headers["ver"] = verVal
        headers["pkg"] = KoApp.default.ko_pkg
        headers["time_zone"] = TimeZone.current.identifier
        headers["device_lang"] = langVal
        var countryVal = "en"
        if let c = Locale.current.regionCode { countryVal = c }
        headers["device_country"] = countryVal
        headers["platform_ver"] = UIDevice.current.systemVersion
        headers["system_language"] = Locale.current.identifier
        headers["sec_ver"] = "0"
        return headers
    }
    
    private func ko_buildHeadersPhase2(phase1: [String: String]) -> [String: String] {
        var headers = Dictionary<String, String>()
        for (k, v) in phase1 { headers[k] = v }
        if !KoApp.default.ko_token.isEmpty {
            headers["Authorization"] = "Bearer " + KoApp.default.ko_token
            headers["user_id"] = KoApp.default.ko_userId
        }
        if KoApp.default.ko_attribution_sdk == "AF" {
            headers["attribution_sdk"] = "AF"
            var v = ""
            if let av = KoApp.default.ko_afVersion { v = av }
            headers["attribution_sdk_ver"] = v
        } else {
            headers["attribution_sdk"] = "AJ"
            var v = ""
            if let av = KoApp.default.ko_ajVersion { v = av }
            headers["attribution_sdk_ver"] = v
        }
        if !KoApp.default.ko_rc_area_code.isEmpty {
            headers["rc_type"] = KoApp.default.ko_rc_area_code
        }
        return headers
    }
    
    // MARK: - Private Methods
    
    /// 执行实际的网络请求
    private func ko_executeRequest(url: String, parameters: [String: Any], encryptionKey: String, retryRemaining: Int, completion: @escaping (KoNetworkResponse) -> Void) {
        let encryptResult = ko_encryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: encryptionKey)
        if encryptResult == nil {
            let response = KoNetworkResponse(code: -500, msg: "encrypt error", data: nil)
            DispatchQueue.main.async { completion(response) }
            return
        }
        let bodyString = String(data: encryptResult!, encoding: .utf8)
        if bodyString == nil {
            let response = KoNetworkResponse(code: -500, msg: "encrypt error", data: nil)
            DispatchQueue.main.async { completion(response) }
            return
        }
        let requestURL = URL(string: url)
        if requestURL == nil {
            let response = KoNetworkResponse(code: -500, msg: "encrypt error", data: nil)
            DispatchQueue.main.async { completion(response) }
            return
        }
        var request = URLRequest(url: requestURL!)
        request.httpMethod = "POST"
        request.httpBody = bodyString!.data(using: .utf8)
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
                    let resp = KoNetworkResponse(code: -501, msg: e.localizedDescription, data: nil)
                    DispatchQueue.main.async { completion(resp) }
                }
                return
            }
            guard let data = data, let rawString = String(data: data, encoding: .utf8) else {
                let resp = KoNetworkResponse(code: -502, msg: "response error", data: nil)
                DispatchQueue.main.async { completion(resp) }
                return
            }
            let decryptedJSON = self.ko_encryption.ko_aesDecryptToJSON(string: rawString, key: encryptionKey)
            let code = decryptedJSON?["code"] as? Int
            if let code = code, code == 0, let json = decryptedJSON {
                let msgVal = (json["msg"] as? String) ?? ""
                let resp = KoNetworkResponse(code: code, msg: msgVal, data: json["data"])
                DispatchQueue.main.async { completion(resp) }
                return
            }
            if retryRemaining > 1 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                    self.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: retryRemaining - 1, completion: completion)
                }
                return
            }
            let finalCode = decryptedJSON?["code"] as? Int ?? -503
            let finalMsg = (decryptedJSON?["msg"] as? String) ?? ""
            let resp = KoNetworkResponse(code: finalCode, msg: finalMsg, data: decryptedJSON?["data"])
            DispatchQueue.main.async { completion(resp) }
        }
        task.resume()
    }
}
