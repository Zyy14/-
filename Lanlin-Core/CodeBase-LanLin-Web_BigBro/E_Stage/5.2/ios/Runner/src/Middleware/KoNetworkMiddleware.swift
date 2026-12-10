import Foundation

public class KoNetworkMiddleware: KoMiddlewareProtocol {

    private let ko_crypto: KoCryptoAdapter
    private let ko_urlSession: URLSession

    init(crypto: KoCryptoAdapter, urlSession: URLSession = .shared) {
        self.ko_crypto = crypto
        self.ko_urlSession = urlSession
    }

    // MARK: - KoMiddlewareProtocol

    func ko_handle(action: KoAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        guard case let .network(networkAction) = action,
              case let .request(url, parameters, completion) = networkAction else {
            next(action)
            return
        }

        ko_post(url: url, parameters: parameters) { response in
            store.ko_dispatch(.network(.response(model: response)))
            completion(response)
        }
    }

    // MARK: - Public API

    func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoResponseModel) -> Void) {
        let fullURL = ko_resolveFullURL(path: url)
        let key = ko_selectEncryptionKey(originalPath: url, resolvedURL: fullURL)

        let body = (parameters ?? [:]).merging(["http_headers": ko_buildHeaders()]) { _, incoming in incoming }

        ko_sendEncryptedPost(url: fullURL, body: body, key: key, attempt: 1, completion: completion)
    }

    func ko_buildHeaders() -> [String: String] {
        let app = KoApp.default
        let language = Locale.current.languageCode ?? "en"
        let appVersion = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""

        var headers: [String: String] = [
            "device-id": app.ko_uuid,
            "model": KoNetworkMiddleware.ko_machineHardwareIdentifier(),
            "lang": language,
            "sys_lan": language,
            "is_anchor": "false",
            "platform": "iOS",
            "ver": appVersion,
            "pkg": app.ko_pkg,
            "time_zone": TimeZone.current.identifier,
            "device_lang": language,
            "device_country": Locale.current.regionCode ?? "en",
            "platform_ver": UIDevice.current.systemVersion,
            "system_language": Locale.current.identifier,
            "sec_ver": "0"
        ]

        let usingAppsFlyer = app.ko_attribution_sdk == "AF"
        headers["attribution_sdk"] = usingAppsFlyer ? "AF" : "AJ"
        headers["attribution_sdk_ver"] = usingAppsFlyer ? (app.ko_afVersion ?? "") : (app.ko_ajVersion ?? "")

        if !app.ko_token.isEmpty {
            headers["Authorization"] = "Bearer " + app.ko_token
            headers["user_id"] = app.ko_userId
        }

        if !app.ko_rc_area_code.isEmpty {
            headers["rc_type"] = app.ko_rc_area_code
        }

        return headers
    }

    func ko_buildRiskParameters() -> [String: Any] {
        let app = KoApp.default
        let entries: [(String, Any)] = [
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

        var params: [String: Any] = [:]
        for entry in entries {
            params[entry.0] = entry.1
        }
        return params
    }

    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        return ko_crypto.ko_aes128Encrypt(data: data, key: key)
    }

    // MARK: - URL Resolution

    private func ko_resolveFullURL(path: String) -> String {
        let app = KoApp.default
        let isAbsolute = path.hasPrefix("http")
        let base = path.contains(app.ko_logLiveChat) ? app.ko_log : app.ko_app
        return isAbsolute ? path : base + path
    }

    // MARK: - Encryption Key Selection

    private func ko_selectEncryptionKey(originalPath: String, resolvedURL: String) -> String {
        let fallback = KoApp.default.ko_encKey
        let wantsConfigKey = originalPath.contains(KoApp.default.ko_getConfig)
        return wantsConfigKey ? (URL(string: resolvedURL)?.host ?? fallback) : fallback
    }

    // MARK: - Encrypted POST with Retry

    private func ko_sendEncryptedPost(url urlString: String,
                                      body: [String: Any],
                                      key: String,
                                      attempt: Int,
                                      completion: @escaping (KoResponseModel) -> Void) {
        guard let url = URL(string: urlString) else {
            DispatchQueue.main.async {
                completion(KoResponseModel(code: -1, msg: "Invalid URL", data: nil))
            }
            return
        }

        guard let request = ko_composeRequest(target: url, payload: ["body": body, "key": key]) else {
            DispatchQueue.main.async {
                completion(KoResponseModel(code: -1, msg: "Encryption failed", data: nil))
            }
            return
        }

        let task = ko_urlSession.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }

            var input: [String: Any] = ["key": key]
            if let data = data { input["data"] = data }
            if let error = error { input["error"] = error }

            let verdict = self.ko_classifyOutcome(input)
            let model = verdict["model"] as? KoResponseModel ?? KoResponseModel(code: -1, msg: "response error", data: nil)
            let shouldRetry = verdict["retry"] as? Bool ?? false

            if shouldRetry {
                self.ko_retryOrFail(url: urlString, body: body, key: key, attempt: attempt,
                                    failureModel: model, completion: completion)
            } else {
                DispatchQueue.main.async {
                    completion(model)
                }
            }
        }
        task.resume()
    }

    // Builds the encrypted POST request, returning nil only when payload encryption fails.
    private func ko_composeRequest(target: URL, payload: [String: Any]) -> URLRequest? {
        let body = payload["body"] as? [String: Any] ?? [:]
        let key = payload["key"] as? String ?? ""

        guard let encryptedData = ko_crypto.ko_aesEncryptToBase64Data(dictionary: body, key: key) else {
            return nil
        }

        var request = URLRequest(url: target, timeoutInterval: 10)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = encryptedData
        return request
    }

    // Turns a raw transport result into a response model plus a retry decision.
    private func ko_classifyOutcome(_ input: [String: Any]) -> [String: Any] {
        let key = input["key"] as? String ?? ""

        if let error = input["error"] as? Error {
            return ["model": KoResponseModel(code: -1, msg: error.localizedDescription, data: nil), "retry": true]
        }

        guard let data = input["data"] as? Data,
              let responseString = String(data: data, encoding: .utf8) else {
            return ["model": KoResponseModel(code: -1, msg: "response error", data: nil), "retry": false]
        }

        guard let json = ko_crypto.ko_aesDecryptToJSON(string: responseString, key: key) else {
            return ["model": KoResponseModel(code: -1, msg: "Decryption failed", data: nil), "retry": true]
        }

        let code = json["code"] as? Int ?? -1
        let msg = json["msg"] as? String ?? ""
        let model = KoResponseModel(code: code, msg: msg, data: json["data"])
        return ["model": model, "retry": !model.ko_isSuccess()]
    }

    private func ko_retryOrFail(url: String,
                                body: [String: Any],
                                key: String,
                                attempt: Int,
                                failureModel: KoResponseModel,
                                completion: @escaping (KoResponseModel) -> Void) {
        if attempt >= 2 {
            DispatchQueue.main.async {
                completion(failureModel)
            }
            return
        }

        let nextAttempt = attempt + 1
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
            self?.ko_sendEncryptedPost(url: url, body: body, key: key, attempt: nextAttempt, completion: completion)
        }
    }

    // MARK: - Device Identifier

    private static func ko_machineHardwareIdentifier() -> String {
        var systemInfo = utsname()
        uname(&systemInfo)

        let mirror = Mirror(reflecting: systemInfo.machine)
        var characters: [CChar] = []
        for child in mirror.children {
            guard let scalar = child.value as? Int8, scalar != 0 else { continue }
            characters.append(scalar)
        }
        characters.append(0)
        return String(cString: characters)
    }
}
