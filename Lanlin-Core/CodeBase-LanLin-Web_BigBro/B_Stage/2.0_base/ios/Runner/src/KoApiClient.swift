import Foundation
import CommonCrypto
import SVProgressHUD

public class KoResponse {
    init() {}
    public var ko_code: Int?
    public var ko_msg: String?
    public var ko_data: Any?
    
    func ko_toJson() -> [String: Any] {
        return [
            "code": (ko_code ?? -200),
            "msg": (ko_msg ?? ""),
            "data": (ko_data ?? {})
        ]
    }
}

public class KoAPIClient {
    
    /// 构建基础HTTP请求头
    public static func ko_baseHeaders() -> [String: String] {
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
    public static func ko_riskParameters() -> [String: Any] {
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
    
    /// 执行POST网络请求
    static func ko_post(_ convertible: String,
                        parameters: [String: Any]? = nil,
                        completion: @escaping (KoResponse) -> Void) {
        
        var urlString = convertible
        if !convertible.hasPrefix("http") {
            urlString = convertible.contains(KoApp.default.ko_logLiveChat) ? KoApp.default.ko_log + convertible : KoApp.default.ko_app + convertible
        }
        
        let isConfig = convertible.contains(KoApp.default.ko_getConfig)
        let encryptionKey = isConfig ? (URL(string: urlString)?.host ?? "") : KoApp.default.ko_encKey
        
        var params = parameters ?? [:]
        params["http_headers"] = ko_baseHeaders()
        
        var attempt: ((Int) -> Void)!
        attempt = { remaining in
            // 1. AES 加密参数
            guard let encryptedData = ko_aesEncryptToBase64Data(dictionary: params, key: encryptionKey),
                  let bodyString = String(data: encryptedData, encoding: .utf8),
                  let url = URL(string: urlString) else {
                let m = KoResponse()
                m.ko_code = -100
                m.ko_msg = "encrypt error"
                completion(m)
                return
            }
            
            var request = URLRequest(url: url)
            request.httpMethod = "POST"
            request.httpBody = bodyString.data(using: .utf8)
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.timeoutInterval = 10
            
            // 2. 发起请求
            let task = URLSession.shared.dataTask(with: request) { data, response, error in
                if let e = error {
                    if remaining > 1 {
                        DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                            attempt(remaining - 1)
                        }
                    } else {
                        DispatchQueue.main.async {
                            let m = KoResponse()
                            m.ko_code = -101
                            m.ko_msg = e.localizedDescription
                            completion(m)
                        }
                    }
                    return
                }
                
                guard let data = data,
                      let rawString = String(data: data, encoding: .utf8) else {
                    DispatchQueue.main.async {
                        let m = KoResponse()
                        m.ko_code = -102
                        m.ko_msg = "respose error"
                        completion(m)
                    }
                    return
                }
                
                // 3. AES 解密
                let decryptedJSON = ko_aesDecryptToJSON(string: rawString, key: encryptionKey)
                let code = decryptedJSON?["code"] as? Int
                
                if let code = code, code == 0, let json = decryptedJSON {
                    let m = KoResponse()
                    m.ko_code = json["code"] as? Int
                    m.ko_msg = (json["msg"] as? String) ?? ""
                    m.ko_data = json["data"]
                    DispatchQueue.main.async {
                        completion(m)
                    }
                } else if remaining > 1 {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                        attempt(remaining - 1)
                    }
                } else {
                    let m = KoResponse()
                    m.ko_code = decryptedJSON?["code"] as? Int
                    m.ko_msg = (decryptedJSON?["msg"] as? String) ?? ""
                    m.ko_data = decryptedJSON?["data"]
                    DispatchQueue.main.async {
                        completion(m)
                    }
                }
            }
            task.resume()
        }
        
        attempt(3)
    }
}

extension KoAPIClient {
    /// 执行自动登录
    static func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        guard KoApp.default.ko_token.count > 0, KoApp.default.ko_user != nil else {
            completion(["result": false, "msg": ""])
            return
        }
        
        ko_getConfig { res in
            if res {
                self.ko_getStrategy(completion: completion)
            } else {
                completion(["result": false, "msg": ""])
            }
        }
    }
    
    /// 执行手动登录
    static func ko_manualLogin(value: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_getConfig { res in
            guard res else {
                completion(["result": false, "msg": ""])
                return
            }
            
            var parameters: [String: Any]
            var url: String
            if value != nil && value!.count > 0 {
                url = KoApp.default.ko_inviteCodeLogin
                parameters = [
                    "code": value!,
                    "type": "2",
                    "isCR" : value == KoApp.default.ko_defaultInviteCode ? "true" : "false"
                ]
            } else {
                url = KoApp.default.ko_oauth
                parameters = [
                    "token": KoApp.default.ko_uuid,
                    "oauthType": "6",
                    "isCR": "true"
                ]
                if let map = KoApp.default.ko_config?["riskControlInfoConfig"] as? [String: Any],
                   let encryptKey = map["k_factor"] as? String {
                    let info = ko_aes128Encrypt(ko_riskParameters(), encryptKey)
                    if info.count > 0 {
                        parameters["info"] = info
                    }
                }
            }
            
            KoAPIClient.ko_post(url, parameters: parameters) { res in
                guard let code = res.ko_code, code == 0, let login = res.ko_data as? [String: Any] else {
                    completion(["result": false, "msg": res.ko_msg ?? ""])
                    return
                }
                
                let token = (login["token"] as? String) ?? ""
                let user = login["userInfo"] as? [String: Any]
                let isFirstRegister = ((login["isFirstRegister"] as? Int) ?? 0) == 1
                KoApp.default.ko_isNewUser = isFirstRegister
                KoApp.default.ko_token = token
                KoApp.default.ko_user = user
                KoApp.default.ko_userId = (user?["userId"] as? String) ?? ""
                
                UserDefaults.standard.set(token, forKey: "token")
                UserDefaults.standard.set(user, forKey: "user_info")
                
                self.ko_getStrategy(completion: completion)
            }
        }
    }
    
    /// 获取应用策略配置
    static fileprivate func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        KoAPIClient.ko_post(KoApp.default.ko_getStrategy, parameters: nil) { res in
            guard let code = res.ko_code, code == 0, let strategy = res.ko_data as? [String: Any] else {
                completion(["result": false, "msg": res.ko_msg ?? ""])
                return
            }
            KoApp.default.ko_strategy = strategy
            KoAnalyticsManager.default.ko_register()
            if KoApp.default.ko_isNewUser {
                KoAnalyticsManager.default.ko_ajRegisterEvent()
            }
            KoAnalyticsManager.default.ko_ajLoginEvent()
            completion(["result": true, "msg": ""])
        }
    }
    
    /// Base64解码工具方法
    static func ko_base64Decoded(_ string: String?) -> String? {
        guard let string = string, let data = Data(base64Encoded: string) else { return nil }
        return String(data: data, encoding: .utf8)
    }
    
    static var ko_isGetConfig = false
    static var ko_getConfigCompletions: [((_ success: Bool) -> Void)] = []
    
    /// 获取应用配置信息
    static func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        if !KoApp.default.ko_encKey.isEmpty {
            completion(true)
            return
        }
        if ko_isGetConfig {
            ko_getConfigCompletions.append(completion)
            return
        }
        ko_isGetConfig = true
        KoAPIClient.ko_post(KoApp.default.ko_getConfig, parameters: ["ver": 0]) { res in
            ko_isGetConfig = false
            guard let code = res.ko_code, code == 0 else {
                completion(false)
                ko_getConfigCompletions.forEach { block in
                    block(false)
                }
                ko_getConfigCompletions.removeAll()
                return
            }
            if let dict = res.ko_data as? [String: String],
               let key3 = ko_base64Decoded(dict["k3"]),
               let key2 = ko_base64Decoded(dict["k2"]),
               var key4 = ko_base64Decoded(dict["k4"]) {
                
                key4 = key4.replacingOccurrences(of: "\r\n", with: "")
                let key = key2 + key3
                KoApp.default.ko_encKey = key
                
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
          
                if let json = ko_aesDecryptToJSON(string: key4, key: key) {
                    KoApp.default.ko_encConfig = dict
                    KoApp.default.ko_config = json
                    if let items = json["items"] as? [[String: Any]] {
                        var map = [String: Any]()
                        for item in items {
                            if let name = item["name"] as? String, let data = item["data"] {
                                map[name] = data
                            }
                        }
                        KoApp.default.ko_rc_area_code = (map["rc_area_code"] as? String) ?? ""
                        KoApp.default.ko_configFbId = (map["app_fb_id"] as? String) ?? ""
                        KoApp.default.ko_configFbToken = (map["app_fb_client_token"] as? String) ?? ""
                        KoApp.default.ko_attribution_sdk = (map["attribution_sdk"] as? String) ?? ""
                        KoApp.default.ko_googleKey = (map["google_translation_key"] as? String) ?? ""
                        if let extensionData = map["app_ext_data"] as? [String : Any] {
                            if let url = extensionData["webIndexUrl"] as? String {
                                KoApp.default.ko_webIndexUrl = url
                            }
                            // 优先使用三位版本号 key，如果没有且第三位是0则回退到两位版本号 key
                            var inviteValue = extensionData[inviteKey3] as? String
                            if inviteValue == nil, let key2 = inviteKey2 {
                                inviteValue = extensionData[key2] as? String
                            }
                            let shouldForceInvite = (inviteValue == "1")
                            if shouldForceInvite {
                                KoApp.default.ko_forceShowOtherMethod = true
                                // 是否为审核模式
                                KoApp.default.ko_showInvite = true
                            }
                        }
                    }
                    completion(true)
                    ko_getConfigCompletions.forEach { block in
                        block(true)
                    }
                    ko_getConfigCompletions.removeAll()
                    return
                }
            }
            completion(false)
            ko_getConfigCompletions.forEach { block in
                block(false)
            }
            ko_getConfigCompletions.removeAll()
        }
    }
    
    // 绑定邀请码
    static func ko_bindInviteCode(_ value: [String: String], completion: @escaping (String) -> Void) {
        let code = value["code"] ?? ""
        if code == KoApp.default.ko_defaultInviteCode {
            completion("Bind Failed".ko_localized)
            return
        }
        let fromA = value["source"] == "2"
        if fromA {
            SVProgressHUD.show()
        }
        let parameters = [
            "invitationCode": code,
            "invitationType": "5",
            "fillType": value["fillType"] ?? "0", // 0-手动 1-自动（AF解析的？）
            "source": value["source"] ?? "1", // 2-A面绑定邀请码 1-其他
        ]
        KoAPIClient.ko_post(KoApp.default.ko_inviteCodeBind, parameters: parameters) { r in
            var success = false
            if let c = r.ko_code, c == 0, let d = r.ko_data as? [String: Any], let isSuccess = d["isSuccess"] as? Bool {
                success = isSuccess
            }
            KoAPIClient.ko_post(KoApp.default.ko_getStrategy, parameters: nil) { res in
                if let code = res.ko_code, code == 0, let strategy = res.ko_data as? [String: Any] {
                    KoApp.default.ko_strategy = strategy
                }
                
                var map: [String: Any] = [:]
                map["strategyData"] = KoApp.default.ko_strategy ?? [:]
                if !success {
                    map["failure"] = "1"
                }
                if fromA {
                    SVProgressHUD.dismiss()
                    if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, isApp {
                        
                    } else {
                        // 在A面绑定邀请码成功后洗回B面
                        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
                            appDelegate.window?.rootViewController = KoNavigationController(rootViewController: KoWebViewController())
                            appDelegate.window?.makeKeyAndVisible()
                        }
                    }
                } else {
                    if !KoApp.default.ko_inWeb {
                        if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, isApp {
                            
                        } else {
                            // 在A面绑定邀请码成功后洗回B面
                            if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
                                let vc = KoWebViewController()
                                vc.ko_bindMap = map
                                appDelegate.window?.rootViewController = KoNavigationController(rootViewController: vc)
                                appDelegate.window?.makeKeyAndVisible()
                            }
                        }
                    } else {
                        NotificationCenter.default.post(name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil, userInfo: map)
                    }
                }
                completion(success ? "" : (r.ko_msg ?? "Bind Failed".ko_localized))
            }
        }
    }
}

extension KoAPIClient {
    /// AES解密并转换为JSON
    public static func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        // 清理 Base64 换行符
        let cleanedBase64 = string.replacingOccurrences(of: "\r\n", with: "")
        guard let encryptedData = Data(base64Encoded: cleanedBase64) else { return nil }
        
        // key 补齐 32 字节
        let keyData = key.padding(toLength: 32, withPad: "0", startingAt: 0).data(using: .utf8)!
        
        guard let decryptedData = ko_aesCrypt(data: encryptedData, keyData: keyData, operation: kCCDecrypt) else {
            return nil
        }
        
        // JSON 解析
        return (try? JSONSerialization.jsonObject(with: decryptedData, options: [])) as? [String: Any]
    }

    /// 将字典AES加密为Base64数据
    public static func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard JSONSerialization.isValidJSONObject(dictionary),
              let jsonData = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else {
            return nil
        }
        
        let keyData = key.padding(toLength: 32, withPad: "0", startingAt: 0).data(using: .utf8)!
        
        guard let encryptedData = ko_aesCrypt(data: jsonData, keyData: keyData, operation: kCCEncrypt) else {
            return nil
        }
        
        let base64String = encryptedData.base64EncodedString()
        return base64String.data(using: .utf8)
    }

    /// AES加密/解密核心方法
    fileprivate static func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let keyLength = kCCKeySizeAES256
        let dataLength = data.count
        let bufferSize = dataLength + kCCBlockSizeAES128
        var buffer = Data(count: bufferSize)
        
        var numBytesProcessed: size_t = 0
        
        let cryptStatus = buffer.withUnsafeMutableBytes { bufferBytes in
            data.withUnsafeBytes { dataBytes in
                keyData.withUnsafeBytes { keyBytes in
                    CCCrypt(CCOperation(operation),
                            CCAlgorithm(kCCAlgorithmAES),
                            CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                            keyBytes.baseAddress, keyLength,
                            nil,
                            dataBytes.baseAddress, dataLength,
                            bufferBytes.baseAddress, bufferSize,
                            &numBytesProcessed)
                }
            }
        }
        
        guard cryptStatus == kCCSuccess else {
            return nil
        }
        return buffer.prefix(numBytesProcessed)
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
