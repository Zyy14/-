//
//  KoNetworkClient.swift
//  Runner
//
//  网络层封装：负责拼 URL、公共头、AES 请求体、URLSession 收发与重试；依赖注入加密与 Session，便于测试与组合根统一装配。
//

import Foundation
import UIKit

// MARK: - 请求上下文（Builder 模式：替代多参数在调用链中传递）

private struct KoRequestContext {
    var urlString: String
    var parameters: [String: Any]
    var encryptionKey: String
    var attemptsRemaining: Int

    func ko_decrementingAttempts() -> KoRequestContext {
        return KoRequestContext(
            urlString: urlString,
            parameters: parameters,
            encryptionKey: encryptionKey,
            attemptsRemaining: attemptsRemaining - 1
        )
    }
}

// MARK: - 响应解析结果（替代 decryptedJSON 散装传递）

private struct KoDecodeResult {
    let json: [String: Any]?
    let isSuccess: Bool

    static func ko_from(json: [String: Any]?) -> KoDecodeResult {
        let code = json?["code"] as? Int
        return KoDecodeResult(json: json, isSuccess: code == 0)
    }
}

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
        let ctx = ko_buildRequestContext(originalURL: url, parameters: parameters)
        ko_executeRequestContext(ctx, completion: completion)
    }

    /// 构建 HTTP 头字典（写入请求体中的 `http_headers` 字段）。
    public func ko_buildHeaders() -> [String: String] {
        let modelId = KoNetworkClient.ko_machineHardwareIdentifier()
        let langCode = Locale.current.languageCode ?? "en"
        let ver = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""

        let baseEntries: [(String, String)] = [
            ("device-id", KoApp.default.ko_uuid),
            ("model", modelId),
            ("lang", langCode),
            ("sys_lan", langCode),
            ("is_anchor", "false"),
            ("platform", "iOS"),
            ("ver", ver),
            ("pkg", KoApp.default.ko_pkg),
            ("time_zone", TimeZone.current.identifier),
            ("device_lang", langCode),
            ("device_country", Locale.current.regionCode ?? "en"),
            ("platform_ver", UIDevice.current.systemVersion),
            ("system_language", Locale.current.identifier),
            ("sec_ver", "0"),
        ]

        var headers = baseEntries.reduce(into: [String: String]()) { $0[$1.0] = $1.1 }

        ko_applyAuthFields(into: &headers)
        ko_applyAttributionFields(into: &headers)
        ko_applyRcTypeField(into: &headers)

        return headers
    }

    /// 风控参数（登录等场景复用）。
    public func ko_buildRiskParameters() -> [String: Any] {
        let pairs: [(String, Any)] = [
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
        return pairs.reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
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

    // MARK: - Header 字段分层填充（D3：层次解耦）

    private func ko_applyAuthFields(into headers: inout [String: String]) {
        guard !KoApp.default.ko_token.isEmpty else { return }
        headers["Authorization"] = "Bearer " + KoApp.default.ko_token
        headers["user_id"] = KoApp.default.ko_userId
    }

    private func ko_applyAttributionFields(into headers: inout [String: String]) {
        let isAF = KoApp.default.ko_attribution_sdk == "AF"
        headers["attribution_sdk"] = isAF ? "AF" : "AJ"
        headers["attribution_sdk_ver"] = isAF ? (KoApp.default.ko_afVersion ?? "") : (KoApp.default.ko_ajVersion ?? "")
    }

    private func ko_applyRcTypeField(into headers: inout [String: String]) {
        let code = KoApp.default.ko_rc_area_code
        if !code.isEmpty { headers["rc_type"] = code }
    }

    // MARK: - 请求上下文构建（B1：管道入口）

    private func ko_buildRequestContext(originalURL: String, parameters: [String: Any]?) -> KoRequestContext {
        let fullURL = KoNetworkClient.ko_resolveFullURLString(fromPathOrAbsoluteURL: originalURL)
        let key = KoNetworkClient.ko_selectEncryptionKey(originalPathOrURL: originalURL, resolvedURL: fullURL)
        var params = parameters ?? [:]
        params["http_headers"] = ko_buildHeaders()
        return KoRequestContext(
            urlString: fullURL,
            parameters: params,
            encryptionKey: key,
            attemptsRemaining: KoNetworkLayerDefaults.ko_maxSendAttempts
        )
    }

    private func ko_executeRequestContext(_ ctx: KoRequestContext, completion: @escaping (KoNetworkResponse) -> Void) {
        ko_sendEncryptedPostChain(
            urlString: ctx.urlString,
            parameters: ctx.parameters,
            encryptionKey: ctx.encryptionKey,
            attemptsRemaining: ctx.attemptsRemaining,
            completion: completion
        )
    }

    // MARK: - 加密 POST 与重试

    private func ko_sendEncryptedPostChain(
        urlString: String,
        parameters: [String: Any],
        encryptionKey: String,
        attemptsRemaining: Int,
        completion: @escaping (KoNetworkResponse) -> Void
    ) {
        let ctx = KoRequestContext(urlString: urlString, parameters: parameters, encryptionKey: encryptionKey, attemptsRemaining: attemptsRemaining)

        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: encryptionKey),
              let bodyString = String(data: encryptedData, encoding: .utf8),
              let requestURL = URL(string: urlString) else {
            ko_deliverOnMain(KoNetworkResponse(code: -1, msg: "encrypt error", data: nil), completion: completion)
            return
        }

        let request = ko_buildURLRequest(url: requestURL, body: bodyString)

        let task = ko_urlSession.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }

            if let e = error {
                self.ko_dispatchRetryOrFail(ctx: ctx, completion: completion) {
                    KoNetworkResponse(code: -1, msg: e.localizedDescription, data: nil)
                }
                return
            }

            guard let data = data, let rawString = String(data: data, encoding: .utf8) else {
                // 与历史行为一致：无响应体时不做重试
                self.ko_deliverOnMain(KoNetworkResponse(code: -1, msg: "response error", data: nil), completion: completion)
                return
            }

            let decoded = KoDecodeResult.ko_from(json: self.ko_encryption.ko_aesDecryptToJSON(string: rawString, key: encryptionKey))
            self.ko_routeDecodeResult(decoded, ctx: ctx, completion: completion)
        }
        task.resume()
    }

    /// A2：策略分发——根据解析结果路由到成功或重试失败两条分支
    private func ko_routeDecodeResult(_ result: KoDecodeResult, ctx: KoRequestContext, completion: @escaping (KoNetworkResponse) -> Void) {
        if result.isSuccess, let json = result.json {
            let response = KoNetworkResponse(code: json["code"] as? Int ?? 0, msg: (json["msg"] as? String) ?? "", data: json["data"])
            ko_deliverOnMain(response, completion: completion)
        } else {
            ko_dispatchRetryOrFail(ctx: ctx, completion: completion) { [result] in
                KoNetworkResponse(
                    code: result.json?["code"] as? Int ?? -1,
                    msg: (result.json?["msg"] as? String) ?? "",
                    data: result.json?["data"]
                )
            }
        }
    }

    /// A2：统一重试分发中介，替代两个分散的 ko_handleTransportFailure / ko_handleDecryptOrBusinessFailure
    private func ko_dispatchRetryOrFail(
        ctx: KoRequestContext,
        completion: @escaping (KoNetworkResponse) -> Void,
        fallbackResponse: @escaping () -> KoNetworkResponse
    ) {
        if ctx.attemptsRemaining > 1 {
            ko_scheduleRetry {
                self.ko_sendEncryptedPostChain(
                    urlString: ctx.urlString,
                    parameters: ctx.parameters,
                    encryptionKey: ctx.encryptionKey,
                    attemptsRemaining: ctx.attemptsRemaining - 1,
                    completion: completion
                )
            }
        } else {
            ko_deliverOnMain(fallbackResponse(), completion: completion)
        }
    }

    private func ko_buildURLRequest(url: URL, body: String) -> URLRequest {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.httpBody = body.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = KoNetworkLayerDefaults.ko_requestTimeoutSeconds
        return request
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
