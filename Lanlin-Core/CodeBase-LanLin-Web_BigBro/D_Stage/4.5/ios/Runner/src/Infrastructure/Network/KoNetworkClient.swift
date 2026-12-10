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
        let resolved = KoNetworkClient.ko_resolveFullURLString(fromPathOrAbsoluteURL: url)
        var merged = parameters ?? [:]
        merged["http_headers"] = ko_buildHeaders()
        let ctx = KoPostContext(
            urlString: resolved,
            parameters: merged,
            encryptionKey: KoNetworkClient.ko_selectEncryptionKey(originalPathOrURL: url, resolvedURL: resolved),
            attemptsRemaining: KoNetworkLayerDefaults.ko_maxSendAttempts
        )
        ko_executePostContext(ctx, completion: completion)
    }

    /// 构建 HTTP 头字典（写入请求体中的 `http_headers` 字段）。
    public func ko_buildHeaders() -> [String: String] {
        var result = ko_collectDeviceHeaders()
        ko_applyAuthHeaders(into: &result)
        ko_applyAttributionHeaders(into: &result)
        ko_applyRcHeaders(into: &result)
        return result
    }

    /// 风控参数（登录等场景复用）。
    public func ko_buildRiskParameters() -> [String: Any] {
        let parts: [(String, Any)] = [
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
        return parts.reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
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

    // MARK: - Header 分段构建

    /// 基础设备信息头
    private func ko_collectDeviceHeaders() -> [String: String] {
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

    /// 鉴权头（token 非空时填充）
    private func ko_applyAuthHeaders(into headers: inout [String: String]) {
        guard !KoApp.default.ko_token.isEmpty else { return }
        headers["Authorization"] = "Bearer " + KoApp.default.ko_token
        headers["user_id"] = KoApp.default.ko_userId
    }

    /// 归因 SDK 头
    private func ko_applyAttributionHeaders(into headers: inout [String: String]) {
        let isAF = KoApp.default.ko_attribution_sdk == "AF"
        headers["attribution_sdk"] = isAF ? "AF" : "AJ"
        headers["attribution_sdk_ver"] = isAF ? (KoApp.default.ko_afVersion ?? "") : (KoApp.default.ko_ajVersion ?? "")
    }

    /// RC 区域码头（非空时填充）
    private func ko_applyRcHeaders(into headers: inout [String: String]) {
        guard !KoApp.default.ko_rc_area_code.isEmpty else { return }
        headers["rc_type"] = KoApp.default.ko_rc_area_code
    }

    // MARK: - 加密 POST 与重试（Pipeline 阶段驱动）

    /// 以上下文对象驱动发送阶段，替代参数列表式递归
    private func ko_executePostContext(_ ctx: KoPostContext, completion: @escaping (KoNetworkResponse) -> Void) {
        guard let encryptedData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: ctx.parameters, key: ctx.encryptionKey),
              let bodyString = String(data: encryptedData, encoding: .utf8),
              let requestURL = URL(string: ctx.urlString) else {
            ko_deliverOnMain(KoNetworkResponse(code: -1, msg: "encrypt error", data: nil), completion: completion)
            return
        }

        let request = ko_buildRequest(url: requestURL, body: bodyString)
        let task = ko_urlSession.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }
            self.ko_processResponse(data: data, error: error, ctx: ctx, completion: completion)
        }
        task.resume()
    }

    /// 组装 URLRequest
    private func ko_buildRequest(url: URL, body: String) -> URLRequest {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.httpBody = body.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = KoNetworkLayerDefaults.ko_requestTimeoutSeconds
        return request
    }

    /// 响应阶段决策：传输错误 / 无数据 / 解密+业务判断
    private func ko_processResponse(data: Data?, error: Error?, ctx: KoPostContext, completion: @escaping (KoNetworkResponse) -> Void) {
        if let e = error {
            ko_retryOrFail(ctx: ctx, fallbackCode: -1, fallbackMsg: e.localizedDescription, fallbackData: nil, completion: completion)
            return
        }
        guard let data = data, let rawString = String(data: data, encoding: .utf8) else {
            // 与历史行为一致：无响应体时不做重试
            ko_deliverOnMain(KoNetworkResponse(code: -1, msg: "response error", data: nil), completion: completion)
            return
        }
        let decryptedJSON = ko_encryption.ko_aesDecryptToJSON(string: rawString, key: ctx.encryptionKey)
        ko_evaluateBusinessResult(json: decryptedJSON, ctx: ctx, completion: completion)
    }

    /// 业务结果决策：code==0 成功，否则重试或终止
    private func ko_evaluateBusinessResult(json: [String: Any]?, ctx: KoPostContext, completion: @escaping (KoNetworkResponse) -> Void) {
        if let json = json, let code = json["code"] as? Int, code == 0 {
            let response = KoNetworkResponse(code: code, msg: (json["msg"] as? String) ?? "", data: json["data"])
            ko_deliverOnMain(response, completion: completion)
        } else {
            let code = json?["code"] as? Int ?? -1
            let msg = (json?["msg"] as? String) ?? ""
            ko_retryOrFail(ctx: ctx, fallbackCode: code, fallbackMsg: msg, fallbackData: json?["data"], completion: completion)
        }
    }

    /// 统一重试/终止决策，替代两个独立的 handleXxxFailure 方法
    private func ko_retryOrFail(ctx: KoPostContext, fallbackCode: Int, fallbackMsg: String, fallbackData: Any?, completion: @escaping (KoNetworkResponse) -> Void) {
        guard ctx.attemptsRemaining > 1 else {
            ko_deliverOnMain(KoNetworkResponse(code: fallbackCode, msg: fallbackMsg, data: fallbackData), completion: completion)
            return
        }
        let next = ctx.withDecrementedAttempts()
        ko_scheduleRetry { self.ko_executePostContext(next, completion: completion) }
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

// MARK: - 发送阶段上下文（替代多参数重试链）

private struct KoPostContext {
    let urlString: String
    let parameters: [String: Any]
    let encryptionKey: String
    let attemptsRemaining: Int

    func withDecrementedAttempts() -> KoPostContext {
        return KoPostContext(urlString: urlString, parameters: parameters, encryptionKey: encryptionKey, attemptsRemaining: attemptsRemaining - 1)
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
