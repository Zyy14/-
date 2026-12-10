//
//  KoNetworkClient.swift
//  Runner
//
//  网络层封装：负责拼 URL、公共头、AES 请求体、URLSession 收发与重试；依赖注入加密与 Session，便于测试与组合根统一装配。
//

import Foundation
import UIKit

/// 业务侧 POST 入口；直接实现 `KoHttpPostingPort` 等六边形端口，无独立 Adapter 包装类。
public class KoNetworkClient {

    // MARK: - Dependencies

    private let ko_encryption: KoEncryption
    private let ko_urlSession: URLSession

    // MARK: - Initialization

    public init(encryption: KoEncryption, urlSession: URLSession = .shared) {
        self.ko_encryption = encryption
        self.ko_urlSession = urlSession
    }

    // MARK: - Public API

    /// 执行 POST：相对路径会拼接 `KoApp` 中的业务 / 日志域名；参数中自动附带 `http_headers`。
    public func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoNetworkResponse) -> Void) {
        /* 原实现保留：
        let fullURL = KoNetworkClient.ko_resolveFullURLString(fromPathOrAbsoluteURL: url)
        let encryptionKey = KoNetworkClient.ko_selectEncryptionKey(originalPathOrURL: url, resolvedURL: fullURL)
        var params = parameters ?? [:]
        params["http_headers"] = ko_buildHeaders()
        ko_sendEncryptedPostChain(
            urlString: fullURL, parameters: params, encryptionKey: encryptionKey,
            attemptsRemaining: KoNetworkLayerDefaults.ko_maxSendAttempts, completion: completion
        )
        */
        let ctx = ko_buildPostContext(originalURL: url, parameters: parameters)
        ko_sendEncryptedPostChain(
            urlString: ctx.resolvedURL,
            parameters: ctx.enrichedParams,
            encryptionKey: ctx.encryptionKey,
            attemptsRemaining: KoNetworkLayerDefaults.ko_maxSendAttempts,
            completion: completion
        )
    }

    /// 构建 HTTP 头字典（写入请求体中的 `http_headers` 字段）。
    public func ko_buildHeaders() -> [String: String] {
        /* 原实现保留：
        let modelId = KoNetworkClient.ko_machineHardwareIdentifier()
        var headers: [String: String] = [:]
        headers["device-id"] = KoApp.default.ko_uuid
        headers["model"] = modelId
        ...
        */
        var headers = ko_buildBaseDeviceHeaders()
        ko_applyAuthHeaders(into: &headers)
        ko_applyAttributionHeaders(into: &headers)
        ko_applyRegionHeaders(into: &headers)
        return headers
    }

    /// 风控参数（登录等场景复用）。
    public func ko_buildRiskParameters() -> [String: Any] {
        /* 原实现保留：
        let modelId = KoNetworkClient.ko_machineHardwareIdentifier()
        let ver = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        var map: [String: Any] = [:]
        map["platform"] = "iOS"
        ...
        */
        let fields: [(String, Any)] = [
            ("platform", "iOS"),
            ("pkg", KoApp.default.ko_pkg),
            ("ver", Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""),
            ("platform_ver", UIDevice.current.systemVersion),
            ("model", KoNetworkClient.ko_machineHardwareIdentifier()),
            ("user_id", KoApp.default.ko_userId),
            ("device_id", KoApp.default.ko_uuid),
            ("system_language", Locale.current.identifier),
            ("time_zone", TimeZone.current.identifier),
        ]
        return fields.reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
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
        guard let request = ko_buildEncryptedRequest(urlString: urlString, parameters: parameters, encryptionKey: encryptionKey) else {
            ko_deliverOnMain(KoNetworkResponse(code: -1, msg: "encrypt error", data: nil), completion: completion)
            return
        }

        let task = ko_urlSession.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }

            if let e = error {
                let ctx: [String: Any] = [
                    "urlString": urlString, "parameters": parameters,
                    "encryptionKey": encryptionKey, "attemptsRemaining": attemptsRemaining,
                    "errorMessage": e.localizedDescription
                ]
                self.ko_handleRetryOrFail(context: ctx, completion: completion)
                return
            }

            guard let data = data, let rawString = String(data: data, encoding: .utf8) else {
                // 与历史行为一致：无响应体时不做重试
                self.ko_deliverOnMain(KoNetworkResponse(code: -1, msg: "response error", data: nil), completion: completion)
                return
            }

            let decryptedJSON = self.ko_encryption.ko_aesDecryptToJSON(string: rawString, key: encryptionKey)
            let code = decryptedJSON?["code"] as? Int

            if let code = code, code == 0, let json = decryptedJSON {
                let response = KoNetworkResponse(code: code, msg: (json["msg"] as? String) ?? "", data: json["data"])
                self.ko_deliverOnMain(response, completion: completion)
            } else {
                var ctx: [String: Any] = [
                    "urlString": urlString, "parameters": parameters,
                    "encryptionKey": encryptionKey, "attemptsRemaining": attemptsRemaining,
                ]
                if let j = decryptedJSON { ctx["response"] = j }
                self.ko_handleRetryOrFail(context: ctx, completion: completion)
            }
        }
        task.resume()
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
                    urlString: urlString, parameters: parameters, encryptionKey: encryptionKey,
                    attemptsRemaining: attemptsRemaining - 1, completion: completion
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
                    urlString: urlString, parameters: parameters, encryptionKey: encryptionKey,
                    attemptsRemaining: attemptsRemaining - 1, completion: completion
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

    // MARK: - Private Helpers

    /// 构建包含已解析 URL、密钥及注入 http_headers 后参数的上下文
    private func ko_buildPostContext(originalURL: String, parameters: [String: Any]?) -> (resolvedURL: String, encryptionKey: String, enrichedParams: [String: Any]) {
        let resolvedURL = KoNetworkClient.ko_resolveFullURLString(fromPathOrAbsoluteURL: originalURL)
        let key = KoNetworkClient.ko_selectEncryptionKey(originalPathOrURL: originalURL, resolvedURL: resolvedURL)
        var params = parameters ?? [:]
        params["http_headers"] = ko_buildHeaders()
        return (resolvedURL, key, params)
    }

    /// 加密参数并组装 URLRequest，失败返回 nil
    private func ko_buildEncryptedRequest(urlString: String, parameters: [String: Any], encryptionKey: String) -> URLRequest? {
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: encryptionKey),
              let bodyString = String(data: encryptedData, encoding: .utf8),
              let requestURL = URL(string: urlString) else { return nil }
        var request = URLRequest(url: requestURL)
        request.httpMethod = "POST"
        request.httpBody = bodyString.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = KoNetworkLayerDefaults.ko_requestTimeoutSeconds
        return request
    }

    /// 统一重试决策：有剩余次数则调度重试，否则从 context 组装最终回调
    private func ko_handleRetryOrFail(context: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        let urlString = context["urlString"] as? String ?? ""
        let parameters = context["parameters"] as? [String: Any] ?? [:]
        let encryptionKey = context["encryptionKey"] as? String ?? ""
        let attemptsRemaining = context["attemptsRemaining"] as? Int ?? 1
        let response = context["response"] as? [String: Any]
        let errorMessage = context["errorMessage"] as? String
        guard attemptsRemaining > 1 else {
            let code = response?["code"] as? Int ?? -1
            let msg = errorMessage ?? (response?["msg"] as? String) ?? ""
            let data = response?["data"]
            ko_deliverOnMain(KoNetworkResponse(code: code, msg: msg, data: data), completion: completion)
            return
        }
        ko_scheduleRetry {
            self.ko_sendEncryptedPostChain(
                urlString: urlString, parameters: parameters, encryptionKey: encryptionKey,
                attemptsRemaining: attemptsRemaining - 1, completion: completion
            )
        }
    }

    /// 构建设备基础字段头（不含鉴权与归因）
    private func ko_buildBaseDeviceHeaders() -> [String: String] {
        let langCode = Locale.current.languageCode ?? "en"
        let pairs: [(String, String)] = [
            ("device-id", KoApp.default.ko_uuid),
            ("model", KoNetworkClient.ko_machineHardwareIdentifier()),
            ("lang", langCode),
            ("sys_lan", langCode),
            ("is_anchor", "false"),
            ("platform", "iOS"),
            ("ver", Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""),
            ("pkg", KoApp.default.ko_pkg),
            ("time_zone", TimeZone.current.identifier),
            ("device_lang", langCode),
            ("device_country", Locale.current.regionCode ?? "en"),
            ("platform_ver", UIDevice.current.systemVersion),
            ("system_language", Locale.current.identifier),
            ("sec_ver", "0"),
        ]
        return Dictionary(uniqueKeysWithValues: pairs)
    }

    /// 向头字典注入鉴权字段（token 非空时）
    private func ko_applyAuthHeaders(into headers: inout [String: String]) {
        guard !KoApp.default.ko_token.isEmpty else { return }
        headers["Authorization"] = "Bearer " + KoApp.default.ko_token
        headers["user_id"] = KoApp.default.ko_userId
    }

    /// 向头字典注入归因 SDK 标识
    private func ko_applyAttributionHeaders(into headers: inout [String: String]) {
        let isAF = KoApp.default.ko_attribution_sdk == "AF"
        headers["attribution_sdk"] = isAF ? "AF" : "AJ"
        headers["attribution_sdk_ver"] = isAF ? (KoApp.default.ko_afVersion ?? "") : (KoApp.default.ko_ajVersion ?? "")
    }

    /// 向头字典注入区域码字段（非空时）
    private func ko_applyRegionHeaders(into headers: inout [String: String]) {
        guard !KoApp.default.ko_rc_area_code.isEmpty else { return }
        headers["rc_type"] = KoApp.default.ko_rc_area_code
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

extension KoNetworkClient: KoHttpRequestHeadersBuildingPort {
    public func ko_buildHttpHeadersDictionary() -> [String: String] {
        return ko_buildHeaders()
    }
}

extension KoNetworkClient: KoLoginCryptoPort {
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        return ko_encryption.ko_aes128Encrypt(data: data, key: key)
    }
}
