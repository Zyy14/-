import Foundation

/// 请求上下文，聚合一次加密 POST 所需的全部状态
private struct KoRequestContext {
    let urlString: String
    let body: [String: Any]
    let encKey: String
    let attempt: Int
    let completion: (KoResponseModel) -> Void
}

public class KoNetworkMiddleware: KoMiddlewareProtocol {

    private let ko_crypto: KoCryptoAdapter
    private let ko_urlSession: URLSession

    init(crypto: KoCryptoAdapter, urlSession: URLSession = .shared) {
        self.ko_crypto = crypto
        self.ko_urlSession = urlSession
    }

    // MARK: - KoMiddlewareProtocol

    /// A2: 策略表驱动，用字典将 networkAction 映射到对应处理闭包
    func ko_handle(action: KoAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        guard case .network(let networkAction) = action else {
            next(action)
            return
        }
        let handlers: [(KoNetworkAction) -> Bool] = [
            { [weak self] na -> Bool in
                guard case .request(let url, let parameters, let completion) = na,
                      let self = self else { return false }
                self.ko_post(url: url, parameters: parameters) { response in
                    store.ko_dispatch(.network(.response(model: response)))
                    completion(response)
                }
                return true
            }
        ]
        let handled = handlers.contains { $0(networkAction) }
        if !handled { next(action) }
    }

    // MARK: - Public API

    /// B3: 管道阶段化 — 先组装上下文对象，再交由发送管道处理
    func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoResponseModel) -> Void) {
        let fullURL = ko_resolveFullURL(path: url)
        var body = parameters ?? [:]
        body["http_headers"] = ko_buildHeaders()
        let ctx = KoRequestContext(
            urlString: fullURL,
            body: body,
            encKey: ko_selectEncryptionKey(originalPath: url, resolvedURL: fullURL),
            attempt: 1,
            completion: completion
        )
        ko_executeRequestContext(ctx)
    }

    /// E1+C1: 声明式分组，委托三个职责独立的私有方法填充各层 Header
    func ko_buildHeaders() -> [String: String] {
        var headers = ko_deviceHeaders()
        ko_mergeAuthHeaders(into: &headers)
        ko_mergeAttributionHeaders(into: &headers)
        if !KoApp.default.ko_rc_area_code.isEmpty {
            headers["rc_type"] = KoApp.default.ko_rc_area_code
        }
        return headers
    }

    /// B1: reduce 函数式映射，将键值对数组折叠为字典
    func ko_buildRiskParameters() -> [String: Any] {
        let app = KoApp.default
        let pairs: [(String, Any)] = [
            ("platform", "iOS"),
            ("pkg", app.ko_pkg),
            ("ver", Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""),
            ("platform_ver", UIDevice.current.systemVersion),
            ("model", KoNetworkMiddleware.ko_machineHardwareIdentifier()),
            ("user_id", app.ko_userId),
            ("device_id", app.ko_uuid),
            ("system_language", Locale.current.identifier),
            ("time_zone", TimeZone.current.identifier)
        ]
        return pairs.reduce(into: [String: Any]()) { result, pair in
            result[pair.0] = pair.1
        }
    }

    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        return ko_crypto.ko_aes128Encrypt(data: data, key: key)
    }

    // MARK: - URL Resolution

    /// A1: 三叉条件分支树 — 绝对URL / 日志路径 / 默认业务路径
    private func ko_resolveFullURL(path: String) -> String {
        let isAbsolute = path.hasPrefix("http")
        if isAbsolute { return path }
        let isLogPath = path.contains(KoApp.default.ko_logLiveChat)
        let base = isLogPath ? KoApp.default.ko_log : KoApp.default.ko_app
        return base + path
    }

    // MARK: - Encryption Key Selection

    /// D1: 外观封装 — 将 host 提取逻辑委托给独立方法，主方法只做决策
    private func ko_selectEncryptionKey(originalPath: String, resolvedURL: String) -> String {
        let isConfigPath = originalPath.contains(KoApp.default.ko_getConfig)
        if isConfigPath, let host = ko_extractHost(from: resolvedURL) {
            return host
        }
        return KoApp.default.ko_encKey
    }

    /// 从 URL 字符串中提取 host
    private func ko_extractHost(from urlString: String) -> String? {
        return URL(string: urlString).flatMap { $0.host }
    }

    // MARK: - Encrypted POST with Retry

    /// B2+D3: 以 KoRequestContext 作为上下文载体，分层处理加密、网络、解密
    private func ko_executeRequestContext(_ ctx: KoRequestContext) {
        guard let url = URL(string: ctx.urlString) else {
            DispatchQueue.main.async { ctx.completion(KoResponseModel(code: -1, msg: "Invalid URL", data: nil)) }
            return
        }
        guard let encryptedData = ko_crypto.ko_aesEncryptToBase64Data(dictionary: ctx.body, key: ctx.encKey) else {
            DispatchQueue.main.async { ctx.completion(KoResponseModel(code: -1, msg: "Encryption failed", data: nil)) }
            return
        }
        var request = URLRequest(url: url, timeoutInterval: 10)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = encryptedData

        ko_urlSession.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }
            if let error = error {
                self.ko_scheduleRetry(ctx: ctx, failureModel: KoResponseModel(code: -1, msg: error.localizedDescription, data: nil))
                return
            }
            guard let data = data, let responseString = String(data: data, encoding: .utf8) else {
                DispatchQueue.main.async { ctx.completion(KoResponseModel(code: -1, msg: "response error", data: nil)) }
                return
            }
            guard let json = self.ko_crypto.ko_aesDecryptToJSON(string: responseString, key: ctx.encKey) else {
                self.ko_scheduleRetry(ctx: ctx, failureModel: KoResponseModel(code: -1, msg: "Decryption failed", data: nil))
                return
            }
            let model = KoResponseModel(code: json["code"] as? Int ?? -1, msg: json["msg"] as? String ?? "", data: json["data"])
            if model.ko_isSuccess() {
                DispatchQueue.main.async { ctx.completion(model) }
            } else {
                self.ko_scheduleRetry(ctx: ctx, failureModel: model)
            }
        }.resume()
    }

    /// A3: 两条独立执行路径 — 重试路径与终止路径通过独立闭包表达，无共享分支
    private func ko_scheduleRetry(ctx: KoRequestContext, failureModel: KoResponseModel) {
        let retryPath: () -> Void = { [weak self] in
            let next = KoRequestContext(
                urlString: ctx.urlString,
                body: ctx.body,
                encKey: ctx.encKey,
                attempt: ctx.attempt + 1,
                completion: ctx.completion
            )
            self?.ko_executeRequestContext(next)
        }
        let failPath: () -> Void = {
            DispatchQueue.main.async { ctx.completion(failureModel) }
        }
        let canRetry = ctx.attempt < 2
        if canRetry {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0, execute: retryPath)
        } else {
            failPath()
        }
    }

    // MARK: - Device Identifier

    /// E2: 改用 withUnsafeBytes 逐字节读取，替代 withMemoryRebound
    private static func ko_machineHardwareIdentifier() -> String {
        var systemInfo = utsname()
        uname(&systemInfo)
        let bytes = withUnsafeBytes(of: &systemInfo.machine) { Array($0) }
        let chars = bytes.prefix(while: { $0 != 0 }).map { Character(UnicodeScalar($0)) }
        return String(chars)
    }

    // MARK: - Header Assembly Helpers

    /// 设备与基础信息层 Header
    private func ko_deviceHeaders() -> [String: String] {
        let app = KoApp.default
        return [
            "device-id": app.ko_uuid,
            "model": KoNetworkMiddleware.ko_machineHardwareIdentifier(),
            "lang": Locale.current.languageCode ?? "en",
            "sys_lan": Locale.current.languageCode ?? "en",
            "is_anchor": "false",
            "platform": "iOS",
            "ver": Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "",
            "pkg": app.ko_pkg,
            "time_zone": TimeZone.current.identifier,
            "device_lang": Locale.current.languageCode ?? "en",
            "device_country": Locale.current.regionCode ?? "en",
            "platform_ver": UIDevice.current.systemVersion,
            "system_language": Locale.current.identifier,
            "sec_ver": "0"
        ]
    }

    /// 用户身份认证层 Header
    private func ko_mergeAuthHeaders(into headers: inout [String: String]) {
        let app = KoApp.default
        guard !app.ko_token.isEmpty else { return }
        headers["Authorization"] = "Bearer " + app.ko_token
        headers["user_id"] = app.ko_userId
    }

    /// 归因 SDK 层 Header
    private func ko_mergeAttributionHeaders(into headers: inout [String: String]) {
        let app = KoApp.default
        let isAF = app.ko_attribution_sdk == "AF"
        headers["attribution_sdk"] = isAF ? "AF" : "AJ"
        headers["attribution_sdk_ver"] = isAF ? (app.ko_afVersion ?? "") : (app.ko_ajVersion ?? "")
    }
}
