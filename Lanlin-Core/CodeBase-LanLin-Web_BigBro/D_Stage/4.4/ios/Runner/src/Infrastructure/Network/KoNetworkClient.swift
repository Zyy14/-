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
        let key = KoNetworkClient.ko_selectEncryptionKey(originalPathOrURL: url, resolvedURL: resolved)
        let merged = ko_mergeHeadersIntoParams(base: parameters ?? [:])
        ko_sendEncryptedPostChain(
            urlString: resolved,
            parameters: merged,
            encryptionKey: key,
            attemptsRemaining: KoNetworkLayerDefaults.ko_maxSendAttempts,
            completion: completion
        )
    }

    /// 构建 HTTP 头字典（写入请求体中的 `http_headers` 字段）。
    public func ko_buildHeaders() -> [String: String] {
        
        var result = ko_collectBaseHeaderFields()
        ko_applyAuthFields(into: &result)
        ko_applyAttributionFields(into: &result)
        ko_applyRegionField(into: &result)
        return result
    }

    /// 风控参数（登录等场景复用）。
    public func ko_buildRiskParameters() -> [String: Any] {
        
        let modelId = KoNetworkClient.ko_machineHardwareIdentifier()
        let ver = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        let keys = ["platform", "pkg", "ver", "platform_ver", "model", "user_id", "device_id", "system_language", "time_zone"]
        let values: [Any] = [
            "iOS",
            KoApp.default.ko_pkg,
            ver,
            UIDevice.current.systemVersion,
            modelId,
            KoApp.default.ko_userId,
            KoApp.default.ko_uuid,
            Locale.current.identifier,
            TimeZone.current.identifier
        ]
        return Dictionary(uniqueKeysWithValues: zip(keys, values))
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

    // MARK: - Header 链式填充

    /// 基础设备与应用字段
    private func ko_collectBaseHeaderFields() -> [String: String] {
        let modelId = KoNetworkClient.ko_machineHardwareIdentifier()
        let lang = Locale.current.languageCode ?? "en"
        let ver = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        let keys = ["device-id", "model", "lang", "sys_lan", "is_anchor", "platform", "ver", "pkg",
                    "time_zone", "device_lang", "device_country", "platform_ver", "system_language", "sec_ver"]
        let vals = [KoApp.default.ko_uuid, modelId, lang, lang, "false", "iOS", ver, KoApp.default.ko_pkg,
                    TimeZone.current.identifier, lang, Locale.current.regionCode ?? "en",
                    UIDevice.current.systemVersion, Locale.current.identifier, "0"]
        return Dictionary(uniqueKeysWithValues: zip(keys, vals))
    }

    /// 认证字段注入（有 token 时才写入）
    private func ko_applyAuthFields(into headers: inout [String: String]) {
        guard !KoApp.default.ko_token.isEmpty else { return }
        headers["Authorization"] = "Bearer " + KoApp.default.ko_token
        headers["user_id"] = KoApp.default.ko_userId
    }

    /// 归因 SDK 字段注入
    private func ko_applyAttributionFields(into headers: inout [String: String]) {
        let isAF = KoApp.default.ko_attribution_sdk == "AF"
        headers["attribution_sdk"] = isAF ? "AF" : "AJ"
        headers["attribution_sdk_ver"] = isAF ? (KoApp.default.ko_afVersion ?? "") : (KoApp.default.ko_ajVersion ?? "")
    }

    /// 地区码字段注入（有值才写入）
    private func ko_applyRegionField(into headers: inout [String: String]) {
        guard !KoApp.default.ko_rc_area_code.isEmpty else { return }
        headers["rc_type"] = KoApp.default.ko_rc_area_code
    }

    // MARK: - 参数合并

    private func ko_mergeHeadersIntoParams(base: [String: Any]) -> [String: Any] {
        var merged = base
        merged["http_headers"] = ko_buildHeaders()
        return merged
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

        let request = ko_buildURLRequest(url: requestURL, body: bodyString)

        let task = ko_urlSession.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }

            if let e = error {
                self.ko_evaluateRetryOrTerminate(
                    urlString: urlString,
                    parameters: parameters,
                    encryptionKey: encryptionKey,
                    attemptsRemaining: attemptsRemaining,
                    completion: completion,
                    terminalResponseProvider: { KoNetworkResponse(code: -1, msg: e.localizedDescription, data: nil) }
                )
                return
            }

            guard let data = data, let rawString = String(data: data, encoding: .utf8) else {
                // 与历史行为一致：无响应体时不做重试
                self.ko_deliverOnMain(KoNetworkResponse(code: -1, msg: "response error", data: nil), completion: completion)
                return
            }

            self.ko_interpretResponse(
                rawString: rawString,
                encryptionKey: encryptionKey,
                urlString: urlString,
                parameters: parameters,
                attemptsRemaining: attemptsRemaining,
                completion: completion
            )
        }
        task.resume()
    }

    /// 构造 URLRequest
    private func ko_buildURLRequest(url: URL, body: String) -> URLRequest {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.httpBody = body.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = KoNetworkLayerDefaults.ko_requestTimeoutSeconds
        return request
    }

    /// 解密并解释响应，成功则回调，否则进入重试/终止分支
    private func ko_interpretResponse(
        rawString: String,
        encryptionKey: String,
        urlString: String,
        parameters: [String: Any],
        attemptsRemaining: Int,
        completion: @escaping (KoNetworkResponse) -> Void
    ) {
        let decryptedJSON = ko_encryption.ko_aesDecryptToJSON(string: rawString, key: encryptionKey)
        let code = decryptedJSON?["code"] as? Int

        if let code = code, code == 0, let json = decryptedJSON {
            let response = KoNetworkResponse(code: code, msg: (json["msg"] as? String) ?? "", data: json["data"])
            ko_deliverOnMain(response, completion: completion)
        } else {
            let captured = decryptedJSON
            ko_evaluateRetryOrTerminate(
                urlString: urlString,
                parameters: parameters,
                encryptionKey: encryptionKey,
                attemptsRemaining: attemptsRemaining,
                completion: completion,
                terminalResponseProvider: {
                    let c = captured?["code"] as? Int ?? -1
                    let m = captured?["msg"] as? String ?? ""
                    return KoNetworkResponse(code: c, msg: m, data: captured?["data"])
                }
            )
        }
    }

    /// 统一重试/终止决策：有剩余次数则重试，否则调用 terminalResponseProvider 生成终态响应
    private func ko_evaluateRetryOrTerminate(
        urlString: String,
        parameters: [String: Any],
        encryptionKey: String,
        attemptsRemaining: Int,
        completion: @escaping (KoNetworkResponse) -> Void,
        terminalResponseProvider: @escaping () -> KoNetworkResponse
    ) {
        guard attemptsRemaining > 1 else {
            ko_deliverOnMain(terminalResponseProvider(), completion: completion)
            return
        }
        ko_scheduleRetry {
            self.ko_sendEncryptedPostChain(
                urlString: urlString,
                parameters: parameters,
                encryptionKey: encryptionKey,
                attemptsRemaining: attemptsRemaining - 1,
                completion: completion
            )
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
