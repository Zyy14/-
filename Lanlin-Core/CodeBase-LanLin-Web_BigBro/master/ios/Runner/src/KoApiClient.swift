import Foundation
import CommonCrypto
import DeviceKit

public class KoResponse {
    init() {}
    public var ko_code: Int?
    public var ko_msg: String?
    public var ko_data: Any?
}

public class KoAPIClient {
    
    /// 构建基础HTTP请求头
    /// 功能：收集设备信息、用户信息、应用信息等构建请求头
    /// 重构检查重点：请求头的统一管理，敏感信息处理，参数验证
    public static func ko_baseHeaders() -> [String: String] {
        var headers = [
            "device-id": KoApp.default.ko_uuid,
            "model": Device.identifier,
            "lang": (Locale.current.languageCode ?? "en"),
            "sys_lan": (Locale.current.languageCode ?? "en"),
            "Authorization": "Bearer " + KoApp.default.ko_token,
            "is_anchor": "false",
            "platform": "iOS",
            "ver": (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""),
            "pkg": KoApp.default.ko_pkg,
            "time_zone": TimeZone.current.identifier,
            "device_lang": (Locale.current.languageCode ?? "en"),
            "device_country": (Locale.current.regionCode ?? "en"),
            "platform_ver": UIDevice.current.systemVersion,
            "system_language": Locale.current.identifier,
            "user_id": KoApp.default.ko_userId,
            "sec_ver": "0"
        ]
        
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
    /// 功能：收集设备和应用信息用于风险控制检查
    /// 重构检查重点：参数的完整性，隐私保护，与基础请求头的重复代码
    public static func ko_riskParameters() -> [String: Any] {
        return [
            "platform": "iOS",
            "pkg": KoApp.default.ko_pkg,
            "ver": Bundle.main.infoDictionary!["CFBundleShortVersionString"] as? String ?? "",
            "platform_ver": UIDevice.current.systemVersion,
            "model": Device.identifier,
            "user_id": KoApp.default.ko_userId,
            "device_id": KoApp.default.ko_uuid,
            "system_language": Locale.current.identifier,
            "time_zone": TimeZone.current.identifier
        ]
    }
    
    /// 执行POST网络请求
    /// 功能：发送加密的POST请求，支持重试机制，自动处理URL构建和参数加密
    /// 重构检查重点：加密逻辑，重试策略，错误处理，URL构建逻辑
    static func ko_post(_ convertible: String,
                        parameters: [String: Any]? = nil,
                        completion: @escaping (KoResponse?) -> Void) {
        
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
                completion(nil)
                return
            }
            
            var request = URLRequest(url: url)
            request.httpMethod = "POST"
            request.httpBody = bodyString.data(using: .utf8)
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            
            // 2. 发起请求
            let task = URLSession.shared.dataTask(with: request) { data, response, error in
                if let _ = error {
                    if remaining > 1 {
                        DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                            attempt(remaining - 1)
                        }
                    } else {
                        DispatchQueue.main.async {
                            completion(nil)
                        }
                    }
                    return
                }
                
                guard let data = data,
                      let rawString = String(data: data, encoding: .utf8) else {
                    DispatchQueue.main.async {
                        completion(nil)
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
    /// 功能：检查本地登录状态，获取配置和策略信息
    /// 重构检查重点：登录状态检查逻辑，异步调用链，错误处理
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
    /// 功能：获取配置，构建登录参数，执行登录，保存用户信息
    /// 重构检查重点：参数构建逻辑，数据存储策略，错误处理，安全性
    static func ko_manualLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_getConfig { res in
            guard res else {
                completion(["result": false, "msg": ""])
                return
            }
            
            var parameters: [String: Any] = [
                "token": KoApp.default.ko_uuid,
                "oauthType": "4"
            ]
            if let map = KoApp.default.ko_config?["riskControlInfoConfig"] as? [String: Any],
               let encryptKey = map["k_factor"] as? String {
                let info = ko_aes128Encrypt(ko_riskParameters(), encryptKey)
                if info.count > 0 {
                    parameters["info"] = info
                }
            }
            KoAPIClient.ko_post(KoApp.default.ko_oauth, parameters: parameters) { res in
                guard let res = res, let code = res.ko_code, code == 0, let login = res.ko_data as? [String: Any] else {
                    completion(["result": false, "msg": res?.ko_msg ?? ""])
                    return
                }
                
                let token = (login["token"] as? String) ?? ""
                let user = login["userInfo"] as? [String: Any]
                let isFirstRegister = ((login["isFirstRegister"] as? Int) ?? 0) == 1
                KoApp.default.ko_isNewUser = isFirstRegister
                KoApp.default.ko_token = token
                KoApp.default.ko_user = user
                KoApp.default.ko_userId = (user?["userId"] as? String) ?? ""
                
                UserDefaults.standard.set(token, forKey: "ko_token")
                UserDefaults.standard.set(user, forKey: "ko_user_info")
                
                self.ko_getStrategy(completion: completion)
            }
        }
    }
    
    /// 获取应用策略配置
    /// 功能：获取策略配置，初始化分析平台，发送用户事件
    /// 重构检查重点：策略数据处理，分析初始化的时机，事件发送逻辑
    static fileprivate func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        KoAPIClient.ko_post(KoApp.default.ko_getStrategy, parameters: nil) { res in
            guard let res = res, let code = res.ko_code, code == 0, let strategy = res.ko_data as? [String: Any] else {
                completion(["result": false, "msg": res?.ko_msg ?? ""])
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
    /// 功能：将Base64字符串解码为普通字符串
    /// 重构检查重点：错误处理，编码格式验证，通用工具的抽取
    static func ko_base64Decoded(_ string: String?) -> String? {
        guard let string = string, let data = Data(base64Encoded: string) else { return nil }
        return String(data: data, encoding: .utf8)
    }
    
    /// 获取应用配置信息
    /// 功能：获取加密配置，解密并解析配置项，设置全局配置参数
    /// 重构检查重点：加密解密逻辑，配置项解析，错误处理，安全性
    static fileprivate func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        KoAPIClient.ko_post(KoApp.default.ko_getConfig, parameters: ["ver": 0]) { res in
            guard let res = res, let code = res.ko_code, code == 0 else {
                completion(false)
                return
            }
            if let dict = res.ko_data as? [String: String],
               let key3 = ko_base64Decoded(dict["k3"]),
               let key2 = ko_base64Decoded(dict["k2"]),
               var key4 = ko_base64Decoded(dict["k4"]) {
                
                key4 = key4.replacingOccurrences(of: "\r\n", with: "")
                let key = key2 + key3
                KoApp.default.ko_encKey = key
                
                if let json = ko_aesDecryptToJSON(string: key4, key: key) {
                    KoApp.default.ko_encConfig = dict
                    KoApp.default.ko_config = json
                    if let items = json["items"] as? [[String: Any]] {
                        let keys = ["rc_area_code", "app_fb_id", "app_fb_client_token", "attribution_sdk", "app_ext_data"]
                        var map = [String: Any]()
                        for item in items {
                            if let name = item["name"] as? String, keys.contains(name), let data = item["data"] {
                                map[name] = data
                            }
                        }
                        KoApp.default.ko_rc_area_code = (map["rc_area_code"] as? String) ?? ""
                        KoApp.default.ko_configFbId = (map["app_fb_id"] as? String) ?? ""
                        KoApp.default.ko_configFbToken = (map["app_fb_client_token"] as? String) ?? ""
                        KoApp.default.ko_attribution_sdk = (map["attribution_sdk"] as? String) ?? ""
                        if let data = map["app_ext_data"] as? [String : Any], let url = data["webIndexUrl"] as? String {
                            KoApp.default.ko_webIndexUrl = url
                        }
                    }
                    completion(true)
                    return
                }
            }
            completion(false)
        }
    }
}

extension KoAPIClient {
    /// AES解密并转换为JSON
    /// 功能：解密Base64编码的AES数据并解析为JSON对象
    /// 重构检查重点：加密算法安全性，错误处理，密钥处理方式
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
    /// 功能：将字典序列化后进行AES加密，然后转换为Base64格式
    /// 重构检查重点：加密算法安全性，错误处理，数据验证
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
    /// 功能：使用AES-256-ECB模式进行数据加密或解密
    /// 重构检查重点：加密模式的安全性，内存管理，错误处理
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
    /// 功能：使用AES-128-ECB模式加密字典数据并返回Base64字符串
    /// 重构检查重点：加密模式的安全性，填充方式，Base64编码处理
    static func ko_aes128Encrypt(_ data: [String: Any], _ key: String) -> String {
        guard key.count == kCCKeySizeAES128 || key.count == kCCKeySizeAES192 || key.count == kCCKeySizeAES256 else {
            return ""
        }
        guard let InputData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else {
            return ""
        }
        let blockSize = kCCBlockSizeAES128
        let padding = blockSize - (InputData.count % blockSize)
        var paddedInputData = InputData
        paddedInputData.append(contentsOf: Array(repeating: UInt8(padding), count: padding))
        
        let encryptedDataLength = paddedInputData.count
        var encryptedBytes = [UInt8](repeating: 0, count: encryptedDataLength)
        var numBytesEncrypted: size_t = 0
        
        let cryptStatus = paddedInputData.withUnsafeBytes { InputBytes in
            key.data(using: .utf8)!.withUnsafeBytes { KeyBytes in
                CCCrypt(
                    CCOperation(kCCEncrypt),
                    CCAlgorithm(kCCAlgorithmAES),
                    CCOptions(kCCOptionECBMode),
                    KeyBytes.baseAddress,
                    key.count,
                    nil,
                    InputBytes.baseAddress,
                    paddedInputData.count,
                    &encryptedBytes,
                    encryptedDataLength,
                    &numBytesEncrypted
                )
            }
        }
        
        guard cryptStatus == kCCSuccess else {
            return ""
        }
        
        let encryptedData = Data(bytes: encryptedBytes, count: numBytesEncrypted)
        
        
        return encryptedData.base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }
}
