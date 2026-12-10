//
//  KoNetworkClient.swift
//  Runner
//
//  网络层封装：拼 URL、公共头、AES 请求体、重试；HTTP 收发经 Alamofire `Session`（配置与注入的 `URLSession.configuration` 对齐）。
//

import Foundation
import UIKit
import Alamofire

/// 业务侧 POST 入口；直接实现 `KoHttpPostingPort` 等六边形端口，无独立 Adapter 包装类。
public class KoNetworkClient {

    // MARK: - Dependencies

    private let ko_encryption: KoEncryption
    private let ko_httpSession: Session

    // MARK: - Initialization

    public init(encryption: KoEncryption, urlSession: URLSession = .shared) {
        self.ko_encryption = encryption
        self.ko_httpSession = Session(configuration: urlSession.configuration)
    }

    // MARK: - Public API

    /// 执行 POST：相对路径会拼接 `KoApp` 中的业务 / 日志域名；参数中自动附带 `http_headers`。
    public func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoNetworkResponse) -> Void) {
        let fullURL = KoNetworkClient.ko_resolveFullURLString(fromPathOrAbsoluteURL: url)
        let encryptionKey = KoNetworkClient.ko_selectEncryptionKey(originalPathOrURL: url, resolvedURL: fullURL)

        var params = parameters ?? [:]
        params["http_headers"] = ko_buildHttpHeadersDictionary()

        ko_sendEncryptedPostChain(
            urlString: fullURL,
            parameters: params,
            encryptionKey: encryptionKey,
            attemptsRemaining: KoNetworkLayerDefaults.ko_maxSendAttempts,
            completion: completion
        )
    }

    /// 构建 HTTP 头字典（写入请求体中的 `http_headers` 字段）。
    public func ko_buildHttpHeadersDictionary() -> [String: String] {
        let modelId = KoNetworkClient.ko_machineHardwareIdentifier()
        var headers: [String: String] = [:]
        headers["device-id"] = KoApp.default.ko_uuid
        headers["model"] = modelId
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

    /// 风控参数（登录等场景复用）。
    public func ko_buildRiskParameters() -> [String: Any] {
        let modelId = KoNetworkClient.ko_machineHardwareIdentifier()
        let ver = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        var map: [String: Any] = [:]
        map["platform"] = "iOS"
        map["pkg"] = KoApp.default.ko_pkg
        map["ver"] = ver
        map["platform_ver"] = UIDevice.current.systemVersion
        map["model"] = modelId
        map["user_id"] = KoApp.default.ko_userId
        map["device_id"] = KoApp.default.ko_uuid
        map["system_language"] = Locale.current.identifier
        map["time_zone"] = TimeZone.current.identifier
        return map
    }

    // MARK: - URL / 密钥（纯函数式静态，便于单测与阅读）

    private static func ko_resolveFullURLString(fromPathOrAbsoluteURL url: String) -> String {
        if url.hasPrefix("http") {
            return url
        }
        let base = url.contains(KoApp.default.ko_logLiveChat) ? KoApp.default.ko_log : KoApp.default.ko_app
        return base + url
    }

    private static func ko_selectEncryptionKey(originalPathOrURL: String, resolvedURL: String) -> String {
        let isConfig = originalPathOrURL.contains(KoApp.default.ko_getConfig)
        if isConfig {
            return URL(string: resolvedURL)?.host ?? ""
        }
        return KoApp.default.ko_encKey
    }

    private static func ko_machineHardwareIdentifier() -> String {
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
    }

    // MARK: - 加密 POST 与重试

    private func ko_sendEncryptedPostChain(
        urlString: String,
        parameters: [String: Any],
        encryptionKey: String,
        attemptsRemaining: Int,
        completion: @escaping (KoNetworkResponse) -> Void
    ) {
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: encryptionKey),
              let bodyString = String(data: encryptedData, encoding: .utf8),
              let requestURL = URL(string: urlString) else {
            ko_deliverOnMain(KoNetworkResponse(code: -1, msg: "encrypt error", data: nil), completion: completion)
            return
        }

        var request = URLRequest(url: requestURL)
        request.httpMethod = "POST"
        request.httpBody = bodyString.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = KoNetworkLayerDefaults.ko_requestTimeoutSeconds

        // 与 `URLSession.dataTask` 对齐：POST 在 body 为空时仍视为成功（再走解密分支），
        // 否则 Alamofire 默认 `DataResponseSerializer` 会把「零长度 body」当成序列化失败并误走传输重试。
        ko_httpSession.request(request)
            .responseData(
                queue: .global(qos: .utility),
                emptyRequestMethods: [.post]
            ) { [weak self] response in
                guard let self = self else {
                    DispatchQueue.main.async {
                        completion(KoNetworkResponse(code: -1, msg: "client released", data: nil))
                    }
                    return
                }

                switch response.result {
                case .failure(let error):
                    self.ko_handleTransportFailure(
                        urlString: urlString,
                        parameters: parameters,
                        encryptionKey: encryptionKey,
                        attemptsRemaining: attemptsRemaining,
                        completion: completion,
                        retryReasonMessage: error.localizedDescription
                    )
                case .success(let data):
                    guard let rawString = String(data: data, encoding: .utf8) else {
                        self.ko_deliverOnMain(KoNetworkResponse(code: -1, msg: "response error", data: nil), completion: completion)
                        return
                    }

                    let decryptedJSON = self.ko_encryption.ko_aesDecryptToJSON(string: rawString, key: encryptionKey)
                    let code = decryptedJSON?["code"] as? Int

                    if let code = code, code == 0, let json = decryptedJSON {
                        let res = KoNetworkResponse(code: code, msg: (json["msg"] as? String) ?? "", data: json["data"])
                        self.ko_deliverOnMain(res, completion: completion)
                    } else {
                        self.ko_handleDecryptOrBusinessFailure(
                            urlString: urlString,
                            parameters: parameters,
                            encryptionKey: encryptionKey,
                            attemptsRemaining: attemptsRemaining,
                            completion: completion,
                            decryptedJSON: decryptedJSON,
                            fallbackMessage: nil
                        )
                    }
                }
            }
    }

    private func ko_handleTransportFailure(
        urlString: String,
        parameters: [String: Any],
        encryptionKey: String,
        attemptsRemaining: Int,
        completion: @escaping (KoNetworkResponse) -> Void,
        retryReasonMessage: String
    ) {
        if attemptsRemaining > 1 {
            ko_scheduleRetry {
                self.ko_sendEncryptedPostChain(
                    urlString: urlString,
                    parameters: parameters,
                    encryptionKey: encryptionKey,
                    attemptsRemaining: attemptsRemaining - 1,
                    completion: completion
                )
            }
        } else {
            ko_deliverOnMain(KoNetworkResponse(code: -1, msg: retryReasonMessage, data: nil), completion: completion)
        }
    }

    private func ko_handleDecryptOrBusinessFailure(
        urlString: String,
        parameters: [String: Any],
        encryptionKey: String,
        attemptsRemaining: Int,
        completion: @escaping (KoNetworkResponse) -> Void,
        decryptedJSON: [String: Any]?,
        fallbackMessage: String?
    ) {
        if attemptsRemaining > 1 {
            ko_scheduleRetry {
                self.ko_sendEncryptedPostChain(
                    urlString: urlString,
                    parameters: parameters,
                    encryptionKey: encryptionKey,
                    attemptsRemaining: attemptsRemaining - 1,
                    completion: completion
                )
            }
        } else {
            let code = decryptedJSON?["code"] as? Int ?? -1
            let msg = fallbackMessage ?? (decryptedJSON?["msg"] as? String) ?? ""
            let data = decryptedJSON?["data"]
            ko_deliverOnMain(KoNetworkResponse(code: code, msg: msg, data: data), completion: completion)
        }
    }

    private func ko_scheduleRetry(_ work: @escaping () -> Void) {
        DispatchQueue.main.asyncAfter(deadline: .now() + KoNetworkLayerDefaults.ko_retryDelaySeconds) {
            work()
        }
    }

    private func ko_deliverOnMain(_ response: KoNetworkResponse, completion: @escaping (KoNetworkResponse) -> Void) {
        DispatchQueue.main.async {
            completion(response)
        }
    }
}

// MARK: - 默认参数（集中修改超时、重试次数）

private final class KoNetworkLayerDefaults {
    static let ko_maxSendAttempts: Int = 3
    static let ko_requestTimeoutSeconds: TimeInterval = 10
    static let ko_retryDelaySeconds: TimeInterval = 1
}

// MARK: - Hexagon ports

extension KoNetworkClient: KoHttpPostingPort {}

extension KoNetworkClient: KoHttpRequestHeadersBuildingPort {}

extension KoNetworkClient: KoLoginCryptoPort {
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        return ko_encryption.ko_aes128Encrypt(data: data, key: key)
    }
}
