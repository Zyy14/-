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
        guard case .network(let networkAction) = action else {
            next(action)
            return
        }
        guard case .request(let url, let parameters, let completion) = networkAction else {
            next(action)
            return
        }
        let dispatchAndComplete: (KoResponseModel) -> Void = { response in
            store.ko_dispatch(.network(.response(model: response)))
            completion(response)
        }
        ko_post(url: url, parameters: parameters, completion: dispatchAndComplete)
    }

    // MARK: - Public API

    func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoResponseModel) -> Void) {
        let context = ko_assemblePostPayload(["path": url, "params": parameters as Any])
        ko_sendEncryptedPost(
            url: context["url"] as? String ?? "",
            body: context["body"] as? [String: Any] ?? [:],
            key: context["key"] as? String ?? "",
            attempt: 1,
            completion: completion
        )
    }

    func ko_buildHeaders() -> [String: String] {
        let app = KoApp.default
        let langCode = Locale.current.languageCode ?? "en"
        let hwModel = KoNetworkMiddleware.ko_machineHardwareIdentifier()
        let appVer = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""

        var pairs: [(String, String)] = [
            ("device-id", app.ko_uuid),
            ("model", hwModel),
            ("lang", langCode),
            ("sys_lan", langCode),
            ("is_anchor", "false"),
            ("platform", "iOS"),
            ("ver", appVer),
            ("pkg", app.ko_pkg),
            ("time_zone", TimeZone.current.identifier),
            ("device_lang", langCode),
            ("device_country", Locale.current.regionCode ?? "en"),
            ("platform_ver", UIDevice.current.systemVersion),
            ("system_language", Locale.current.identifier),
            ("sec_ver", "0")
        ]

        if !app.ko_token.isEmpty {
            pairs.append(("Authorization", "Bearer " + app.ko_token))
            pairs.append(("user_id", app.ko_userId))
        }

        if app.ko_attribution_sdk == "AF" {
            pairs.append(("attribution_sdk", "AF"))
            pairs.append(("attribution_sdk_ver", app.ko_afVersion ?? ""))
        } else {
            pairs.append(("attribution_sdk", "AJ"))
            pairs.append(("attribution_sdk_ver", app.ko_ajVersion ?? ""))
        }

        if !app.ko_rc_area_code.isEmpty {
            pairs.append(("rc_type", app.ko_rc_area_code))
        }

        return Dictionary(uniqueKeysWithValues: pairs)
    }

    func ko_buildRiskParameters() -> [String: Any] {
        let app = KoApp.default
        let hwModel = KoNetworkMiddleware.ko_machineHardwareIdentifier()
        let appVer = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""

        let generators: [(String, () -> Any)] = [
            ("platform", { "iOS" }),
            ("pkg", { app.ko_pkg }),
            ("ver", { appVer }),
            ("platform_ver", { UIDevice.current.systemVersion }),
            ("model", { hwModel }),
            ("user_id", { app.ko_userId }),
            ("device_id", { app.ko_uuid }),
            ("system_language", { Locale.current.identifier }),
            ("time_zone", { TimeZone.current.identifier })
        ]

        var params: [String: Any] = [:]
        for (key, generator) in generators {
            params[key] = generator()
        }
        return params
    }

    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        return ko_crypto.ko_aes128Encrypt(data: data, key: key)
    }

    // MARK: - URL Resolution

    private func ko_resolveFullURL(path: String) -> String {
        guard !path.hasPrefix("http") else {
            return path
        }
        let app = KoApp.default
        let isLogPath = path.contains(app.ko_logLiveChat)
        let base = isLogPath ? app.ko_log : app.ko_app
        return base + path
    }

    // MARK: - Encryption Key Selection

    private func ko_selectEncryptionKey(originalPath: String, resolvedURL: String) -> String {
        guard originalPath.contains(KoApp.default.ko_getConfig) else {
            return KoApp.default.ko_encKey
        }
        return URL(string: resolvedURL)?.host ?? KoApp.default.ko_encKey
    }

    // MARK: - Request Assembly

    /// Assembles full URL, encrypted body, and key from raw path and parameters
    private func ko_assemblePostPayload(_ input: [String: Any]) -> [String: Any] {
        let path = input["path"] as? String ?? ""
        let params = input["params"] as? [String: Any]
        let fullURL = ko_resolveFullURL(path: path)
        let encKey = ko_selectEncryptionKey(originalPath: path, resolvedURL: fullURL)
        var body: [String: Any] = params ?? [:]
        body["http_headers"] = ko_buildHeaders()
        return ["url": fullURL, "body": body, "key": encKey]
    }

    // MARK: - Encrypted POST with Retry

    private func ko_sendEncryptedPost(url urlString: String,
                                      body: [String: Any],
                                      key: String,
                                      attempt: Int,
                                      completion: @escaping (KoResponseModel) -> Void) {
        let prepared = ko_prepareEncryptedRequest(["url": urlString, "body": body, "key": key])
        guard let request = prepared["request"] as? URLRequest else {
            DispatchQueue.main.async {
                completion(KoResponseModel(code: -1, msg: prepared["error"] as? String ?? "", data: nil))
            }
            return
        }

        let task = ko_urlSession.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }

            var responseInfo: [String: Any] = ["key": key]
            if let error = error {
                responseInfo["error_msg"] = error.localizedDescription
            }
            if let data = data {
                responseInfo["data"] = data
            }

            let result = self.ko_parseEncryptedResponse(responseInfo)
            let model = result["model"] as? KoResponseModel ?? KoResponseModel(code: -1, msg: "", data: nil)
            let directFail = result["directFail"] as? Bool ?? false

            if model.ko_isSuccess() {
                DispatchQueue.main.async { completion(model) }
            } else if directFail {
                DispatchQueue.main.async { completion(model) }
            } else {
                self.ko_retryOrFail(url: urlString, body: body, key: key, attempt: attempt,
                                    failureModel: model, completion: completion)
            }
        }
        task.resume()
    }

    /// Validates URL and encrypts request body into a URLRequest
    private func ko_prepareEncryptedRequest(_ config: [String: Any]) -> [String: Any] {
        let urlString = config["url"] as? String ?? ""
        let body = config["body"] as? [String: Any] ?? [:]
        let key = config["key"] as? String ?? ""

        guard let url = URL(string: urlString) else {
            return ["error": "Invalid URL"]
        }
        guard let encryptedData = ko_crypto.ko_aesEncryptToBase64Data(dictionary: body, key: key) else {
            return ["error": "Encryption failed"]
        }

        var request = URLRequest(url: url, timeoutInterval: 10)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = encryptedData
        return ["request": request]
    }

    /// Decrypts raw response data and parses into a result dictionary with model
    private func ko_parseEncryptedResponse(_ info: [String: Any]) -> [String: Any] {
        if let errorMsg = info["error_msg"] as? String {
            return ["model": KoResponseModel(code: -1, msg: errorMsg, data: nil)]
        }

        guard let data = info["data"] as? Data,
              let responseString = String(data: data, encoding: .utf8) else {
            return ["model": KoResponseModel(code: -1, msg: "response error", data: nil), "directFail": true]
        }

        let key = info["key"] as? String ?? ""
        guard let json = ko_crypto.ko_aesDecryptToJSON(string: responseString, key: key) else {
            return ["model": KoResponseModel(code: -1, msg: "Decryption failed", data: nil)]
        }

        let code = json["code"] as? Int ?? -1
        let msg = json["msg"] as? String ?? ""
        let resultData = json["data"]
        return ["model": KoResponseModel(code: code, msg: msg, data: resultData)]
    }

    private func ko_retryOrFail(url: String,
                                body: [String: Any],
                                key: String,
                                attempt: Int,
                                failureModel: KoResponseModel,
                                completion: @escaping (KoResponseModel) -> Void) {
        guard attempt < 2 else {
            DispatchQueue.main.async { completion(failureModel) }
            return
        }
        let retryContext: [String: Any] = ["url": url, "body": body, "key": key, "attempt": attempt + 1]
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
            self?.ko_sendEncryptedPost(
                url: retryContext["url"] as? String ?? "",
                body: retryContext["body"] as? [String: Any] ?? [:],
                key: retryContext["key"] as? String ?? "",
                attempt: retryContext["attempt"] as? Int ?? 2,
                completion: completion
            )
        }
    }

    // MARK: - Device Identifier

    private static func ko_machineHardwareIdentifier() -> String {
        var size: size_t = 0
        sysctlbyname("hw.machine", nil, &size, nil, 0)
        var machine = [CChar](repeating: 0, count: size)
        sysctlbyname("hw.machine", &machine, &size, nil, 0)
        return String(cString: machine)
    }
}
