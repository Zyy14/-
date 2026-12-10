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
            let handled = ko_dispatchNetworkRequest(networkAction, routing: { response in
                store.ko_dispatch(.network(KoNetworkAction.ko_response(model: response)))
            })
            if !handled {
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
        var body: [String: Any] = [:]
        if let parameters = parameters {
            body.merge(parameters) { _, new in new }
        }
        body["http_headers"] = ko_buildHeaders()
        ko_sendEncryptedPost(url: fullURL, body: body, key: key, attempt: 1, completion: completion)
    }

    func ko_buildHeaders() -> [String: String] {
        let app = KoApp.default
        let langCode = Locale.current.languageCode ?? "en"
        let machineId = KoNetworkMiddleware.ko_machineHardwareIdentifier()

        var headers: [String: String] = [
            "device-id": app.ko_uuid,
            "model": machineId,
            "platform": "iOS",
            "is_anchor": "false",
            "sec_ver": "0"
        ]

        headers["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        headers["pkg"] = app.ko_pkg
        headers["platform_ver"] = UIDevice.current.systemVersion

        let localeMap: [String: String] = [
            "lang": langCode,
            "sys_lan": langCode,
            "device_lang": langCode,
            "device_country": Locale.current.regionCode ?? "en",
            "time_zone": TimeZone.current.identifier,
            "system_language": Locale.current.identifier
        ]
        headers.merge(localeMap) { _, new in new }

        if !app.ko_token.isEmpty {
            headers["Authorization"] = "Bearer " + app.ko_token
            headers["user_id"] = app.ko_userId
        }

        let sdkType = app.ko_attribution_sdk
        if sdkType == "AF" {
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
        let hardwareInfo: [String: Any] = [
            "platform": "iOS",
            "model": KoNetworkMiddleware.ko_machineHardwareIdentifier(),
            "platform_ver": UIDevice.current.systemVersion,
            "ver": Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "",
            "pkg": app.ko_pkg
        ]
        var result = hardwareInfo
        result["user_id"] = app.ko_userId
        result["device_id"] = app.ko_uuid
        result["system_language"] = Locale.current.identifier
        result["time_zone"] = TimeZone.current.identifier
        return result
    }

    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        return ko_crypto.ko_aes128Encrypt(data: data, key: key)
    }

    // MARK: - URL Resolution

    private func ko_resolveFullURL(path: String) -> String {
        if path.hasPrefix("http") {
            return path
        }
        var base = KoApp.default.ko_app
        if path.contains(KoApp.default.ko_logLiveChat) {
            base = KoApp.default.ko_log
        }
        return base + path
    }

    // MARK: - Encryption Key Selection

    private func ko_selectEncryptionKey(originalPath: String, resolvedURL: String) -> String {
        let isConfigPath = originalPath.contains(KoApp.default.ko_getConfig)
        if isConfigPath {
            let components = URLComponents(string: resolvedURL)
            if let host = components?.host {
                return host
            }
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

        var request = URLRequest(url: url)
        request.timeoutInterval = 10
        request.httpMethod = "POST"
        request.httpBody = encryptedData
        request.addValue("application/json", forHTTPHeaderField: "Content-Type")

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

            let decoded = self.ko_decodeEncryptedResponse(["text": responseString, "key": key])
            if let model = decoded, model.ko_isSuccess() {
                DispatchQueue.main.async {
                    completion(model)
                }
            } else {
                let failModel = decoded ?? KoResponseModel(code: -1, msg: "Decryption failed", data: nil)
                self.ko_retryOrFail(url: urlString, body: body, key: key, attempt: attempt,
                                    failureModel: failModel,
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
        let exhausted = attempt >= 2
        let deliverFailure = {
            DispatchQueue.main.async {
                completion(failureModel)
            }
        }
        if exhausted {
            deliverFailure()
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
            self?.ko_sendEncryptedPost(url: url, body: body, key: key, attempt: attempt + 1, completion: completion)
        }
    }

    // MARK: - Device Identifier

    private static func ko_machineHardwareIdentifier() -> String {
        var systemInfo = utsname()
        uname(&systemInfo)
        let mirror = Mirror(reflecting: systemInfo.machine)
        var cString: [CChar] = []
        for child in mirror.children {
            if let byte = child.value as? Int8 {
                if byte == 0 { break }
                cString.append(byte)
            }
        }
        cString.append(0)
        return String(cString: cString)
    }

    // MARK: - Private Helpers

    // Routes network action with decoupled response callback
    private func ko_dispatchNetworkRequest(_ action: KoNetworkAction, routing: @escaping (KoResponseModel) -> Void) -> Bool {
        if action.ko_isRequest(),
           let url = action.ko_url,
           let completion = action.ko_completion {
            ko_post(url: url, parameters: action.ko_parameters) { response in
                routing(response)
                completion(response)
            }
            return true
        }
        return false
    }

    // Decodes encrypted response text into model
    private func ko_decodeEncryptedResponse(_ info: [String: Any]) -> KoResponseModel? {
        let text = info["text"] as? String
        let key = info["key"] as? String
        if let t = text, let k = key, let json = ko_crypto.ko_aesDecryptToJSON(string: t, key: k) {
            let code = json["code"] as? Int ?? -1
            let msg = json["msg"] as? String ?? ""
            let resultData = json["data"]
            return KoResponseModel(code: code, msg: msg, data: resultData)
        }
        return nil
    }
}
