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
        switch action {
        case .network(let networkAction):
            switch networkAction {
            case .request(let url, let parameters, let completion):
                ko_post(url: url, parameters: parameters) { response in
                    store.ko_dispatch(.network(.response(model: response)))
                    completion(response)
                }
            default:
                next(action)
            }
        default:
            next(action)
        }
    }

    // MARK: - Public API

    func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoResponseModel) -> Void) {
        let fullURL = ko_resolveFullURL(path: url)
        let key = ko_selectEncryptionKey(originalPath: url, resolvedURL: fullURL)
        let headers = ko_buildHeaders()

        var body: [String: Any] = parameters ?? [:]
        body["http_headers"] = headers

        ko_sendEncryptedPost(url: fullURL, body: body, key: key, attempt: 1, completion: completion)
    }

    func ko_buildHeaders() -> [String: String] {
        var headers: [String: String] = [:]
        let app = KoApp.default

        headers["device-id"] = app.ko_uuid
        headers["model"] = KoNetworkMiddleware.ko_machineHardwareIdentifier()
        headers["lang"] = Locale.current.languageCode ?? "en"
        headers["sys_lan"] = Locale.current.languageCode ?? "en"
        headers["is_anchor"] = "false"
        headers["platform"] = "iOS"
        headers["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        headers["pkg"] = app.ko_pkg
        headers["time_zone"] = TimeZone.current.identifier
        headers["device_lang"] = Locale.current.languageCode ?? "en"
        headers["device_country"] = Locale.current.regionCode ?? "en"
        headers["platform_ver"] = UIDevice.current.systemVersion
        headers["system_language"] = Locale.current.identifier
        headers["sec_ver"] = "0"

        if !app.ko_token.isEmpty {
            headers["Authorization"] = "Bearer " + app.ko_token
            headers["user_id"] = app.ko_userId
        }

        if app.ko_attribution_sdk == "AF" {
            headers["attribution_sdk"] = "AF"
            headers["attribution_sdk_ver"] = app.ko_afVersion ?? ""
        } else {
            headers["attribution_sdk"] = "AJ"
            headers["attribution_sdk_ver"] = app.ko_ajVersion ?? ""
        }

        if !app.ko_rc_area_code.isEmpty {
            headers["rc_type"] = app.ko_rc_area_code
        }

        return headers
    }

    func ko_buildRiskParameters() -> [String: Any] {
        let app = KoApp.default
        var params: [String: Any] = [:]
        params["platform"] = "iOS"
        params["pkg"] = app.ko_pkg
        params["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        params["platform_ver"] = UIDevice.current.systemVersion
        params["model"] = KoNetworkMiddleware.ko_machineHardwareIdentifier()
        params["user_id"] = app.ko_userId
        params["device_id"] = app.ko_uuid
        params["system_language"] = Locale.current.identifier
        params["time_zone"] = TimeZone.current.identifier
        return params
    }

    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        return ko_crypto.ko_aes128Encrypt(data: data, key: key)
    }

    // MARK: - URL Resolution

    private func ko_resolveFullURL(path: String) -> String {
        if path.hasPrefix("http") {
            return path
        }
        let base = path.contains(KoApp.default.ko_logLiveChat) ? KoApp.default.ko_log : KoApp.default.ko_app
        return base + path
    }

    // MARK: - Encryption Key Selection

    private func ko_selectEncryptionKey(originalPath: String, resolvedURL: String) -> String {
        if originalPath.contains(KoApp.default.ko_getConfig),
           let url = URL(string: resolvedURL),
           let host = url.host {
            return host
        }
        return KoApp.default.ko_encKey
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

        guard let encryptedData = ko_crypto.ko_aesEncryptToBase64Data(dictionary: body, key: key) else {
            DispatchQueue.main.async {
                completion(KoResponseModel(code: -1, msg: "Encryption failed", data: nil))
            }
            return
        }

        var request = URLRequest(url: url, timeoutInterval: 10)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = encryptedData

        let task = ko_urlSession.dataTask(with: request) { [weak self] data, response, error in
            guard let self = self else { return }

            if let error = error {
                self.ko_retryOrFail(url: urlString, body: body, key: key, attempt: attempt,
                                    failureModel: KoResponseModel(code: -1, msg: error.localizedDescription, data: nil),
                                    completion: completion)
                return
            }

            guard let data = data,
                  let responseString = String(data: data, encoding: .utf8) else {
                DispatchQueue.main.async {
                    completion(KoResponseModel(code: -1, msg: "response error", data: nil))
                }
                return
            }

            guard let json = self.ko_crypto.ko_aesDecryptToJSON(string: responseString, key: key) else {
                self.ko_retryOrFail(url: urlString, body: body, key: key, attempt: attempt,
                                    failureModel: KoResponseModel(code: -1, msg: "Decryption failed", data: nil),
                                    completion: completion)
                return
            }

            let code = json["code"] as? Int ?? -1
            let msg = json["msg"] as? String ?? ""
            let resultData = json["data"]
            let model = KoResponseModel(code: code, msg: msg, data: resultData)

            if model.ko_isSuccess() {
                DispatchQueue.main.async {
                    completion(model)
                }
            } else {
                self.ko_retryOrFail(url: urlString, body: body, key: key, attempt: attempt,
                                    failureModel: model,
                                    completion: completion)
            }
        }
        task.resume()
    }

    private func ko_retryOrFail(url: String,
                                body: [String: Any],
                                key: String,
                                attempt: Int,
                                failureModel: KoResponseModel,
                                completion: @escaping (KoResponseModel) -> Void) {
        if attempt < 2 {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
                self?.ko_sendEncryptedPost(url: url, body: body, key: key, attempt: attempt + 1, completion: completion)
            }
        } else {
            DispatchQueue.main.async {
                completion(failureModel)
            }
        }
    }

    // MARK: - Device Identifier

    private static func ko_machineHardwareIdentifier() -> String {
        var systemInfo = utsname()
        uname(&systemInfo)
        return withUnsafePointer(to: &systemInfo.machine) {
            $0.withMemoryRebound(to: CChar.self, capacity: 1) {
                String(cString: $0)
            }
        }
    }
}
