import Foundation

protocol KoRemotePushConnecting: AnyObject {
    func ko_connectRemotePush()
}

public class KoAuthMiddleware: KoMiddlewareProtocol {

    private let ko_network: KoNetworkMiddleware
    private let ko_configRepo: KoConfigRepository
    private let ko_userRepo: KoUserRepository
    private let ko_crypto: KoCryptoAdapter
    weak var ko_pushMiddleware: KoRemotePushConnecting?

    private var ko_isGetConfig: Bool = false
    private var ko_getConfigCompletions: [(Bool) -> Void] = []

    var ko_showHud: (() -> Void)?
    var ko_dismissHud: (() -> Void)?
    var ko_switchToWebView: (([String: Any]?) -> Void)?
    var ko_postBindNotification: (([String: Any]?) -> Void)?

    init(network: KoNetworkMiddleware,
         configRepo: KoConfigRepository,
         userRepo: KoUserRepository,
         crypto: KoCryptoAdapter) {
        self.ko_network = network
        self.ko_configRepo = configRepo
        self.ko_userRepo = userRepo
        self.ko_crypto = crypto
    }

    // MARK: - KoMiddlewareProtocol

    func ko_handle(action: KoAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        switch action {
        case .auth(let authAction):
            ko_handleAuth(action: authAction, store: store, next: next)
        case .config(let configAction):
            ko_handleConfig(action: configAction, store: store, next: next)
        default:
            next(action)
        }
    }

    // MARK: - Auth Action Handling

    private func ko_handleAuth(action: KoAuthAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        let forward: () -> Void = { next(.auth(action)) }

        switch action {
        case .autoLogin(let completion):
            ko_performAutoLogin(store: store, completion: completion)
        case .manualLogin(let inviteCode, let completion):
            ko_performManualLogin(inviteCode: inviteCode, store: store, completion: completion)
        case .inviteCodeLogin(let code, let completion):
            ko_performInviteCodeLogin(code: code, store: store, completion: completion)
        case .bindInviteCode(let parameters, let completion):
            ko_performBindInviteCode(parameters: parameters, store: store, completion: completion)
        case .loginSuccess(let loginData):
            ko_handleLoginSuccess(loginData: loginData, store: store)
            forward()
        case .loginFailed(_):
            forward()
        case .logout:
            ko_handleLogout(store: store)
            forward()
        case .clearSession:
            ko_userRepo.ko_clearUser()
            forward()
        }
    }

    // MARK: - Config Action Handling

    private func ko_handleConfig(action: KoConfigAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        switch action {
        case .getConfig(let completion):
            ko_performGetConfig(store: store, completion: completion)

        case .getStrategy(let completion):
            ko_performGetStrategy(store: store, completion: completion)

        case .configLoaded(let config, let encConfig, let encKey):
            ko_applyConfigResult(config: config, context: ["encConfig": encConfig, "encKey": encKey])
            next(.config(action))

        case .strategyLoaded(let strategy):
            ko_configRepo.ko_saveStrategy(strategy: strategy)
            next(.config(action))

        case .configFailed:
            next(.config(action))

        case .updateLanguage(let code):
            KoLanguageManager.ko_setLanguage(code: code)
            next(.config(action))
        }
    }

    private func ko_applyConfigResult(config: [String: Any], context: [String: Any]) {
        ko_configRepo.ko_saveConfig(config: config)
        if let encConfig = context["encConfig"] as? [String: String] {
            ko_configRepo.ko_saveEncConfig(encConfig: encConfig)
        }
        if let encKey = context["encKey"] as? String {
            KoApp.default.ko_encKey = encKey
        }
        ko_configRepo.ko_parseConfigItems(config: config)
    }

    // MARK: - getConfig

    private func ko_performGetConfig(store: KoAppStore, completion: @escaping (Bool) -> Void) {
        if !KoApp.default.ko_encKey.isEmpty {
            completion(true)
            return
        }

        if ko_isGetConfig {
            ko_getConfigCompletions.append(completion)
            return
        }

        ko_isGetConfig = true
        ko_getConfigCompletions.append(completion)

        let params: [String: Any] = ["ver": 0]
        ko_network.ko_post(url: KoApp.default.ko_getConfig, parameters: params) { [weak self] response in
            guard let self = self else { return }
            defer { self.ko_isGetConfig = false }

            guard response.ko_isSuccess(),
                  let data = response.ko_data as? [String: String] else {
                self.ko_resolveConfigCompletions(success: false)
                store.ko_dispatch(.config(.configFailed))
                return
            }

            let decrypted = self.ko_decryptConfigPayload(data)
            guard let configJSON = decrypted.0, let compositeKey = decrypted.1 else {
                self.ko_resolveConfigCompletions(success: false)
                store.ko_dispatch(.config(.configFailed))
                return
            }

            store.ko_dispatch(.config(.configLoaded(config: configJSON, encConfig: data, encKey: compositeKey)))
            self.ko_resolveConfigCompletions(success: true)
        }
    }

    private func ko_decryptConfigPayload(_ data: [String: String]) -> ([String: Any]?, String?) {
        guard let k3 = ko_crypto.ko_base64Decode(string: data["k3"]),
              let k2 = ko_crypto.ko_base64Decode(string: data["k2"]),
              var k4Decoded = ko_crypto.ko_base64Decode(string: data["k4"]) else {
            return (nil, nil)
        }
        let compositeKey = k2 + k3
        k4Decoded = k4Decoded.replacingOccurrences(of: "\r\n", with: "")
        let json = ko_crypto.ko_aesDecryptToJSON(string: k4Decoded, key: compositeKey)
        if json == nil {
            return (nil, nil)
        }
        return (json, compositeKey)
    }

    private func ko_resolveConfigCompletions(success: Bool) {
        let pending = ko_getConfigCompletions
        ko_getConfigCompletions.removeAll()
        pending.forEach { $0(success) }
    }

    // MARK: - getStrategy

    private func ko_performGetStrategy(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { [weak self] response in
            guard response.ko_isSuccess(), let data = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": ""])
                return
            }

            store.ko_dispatch(.config(.strategyLoaded(strategy: data)))

            if let strategyData = data["data"] as? [String: Any] {
                self?.ko_resolveWebIndexUrl(strategyData)
            }

            completion(["result": true, "msg": ""])
        }
    }

    private func ko_resolveWebIndexUrl(_ strategyData: [String: Any]) {
        let url2 = strategyData["webIndexUrl2"] as? String
        let url1 = strategyData["webIndexUrl"] as? String

        if let v2 = url2, !v2.isEmpty,
           var components = URLComponents(string: KoApp.default.ko_appWebUrl) {
            var segments = components.path.split(separator: "/").map(String.init)
            guard !segments.isEmpty else { return }
            segments[segments.count - 1] = v2
            components.path = "/" + segments.joined(separator: "/") + "/"
            KoApp.default.ko_webIndexUrl = components.url?.absoluteString
        } else if let v1 = url1, !v1.isEmpty {
            KoApp.default.ko_webIndexUrl = v1
        }
    }

    // MARK: - autoLogin

    private func ko_performAutoLogin(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        let loggedIn = ko_userRepo.ko_isLoggedIn()
        guard loggedIn else {
            completion(["result": false, "msg": ""])
            return
        }

        ko_performGetConfig(store: store) { [weak self] ready in
            guard let self = self, ready else {
                completion(["result": false, "msg": ""])
                return
            }
            self.ko_finalizeAutoLogin(store: store, completion: completion)
        }
    }

    private func ko_finalizeAutoLogin(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_pushMiddleware?.ko_connectRemotePush()
        ko_performGetStrategy(store: store) { result in
            if let ok = result["result"] as? Bool, ok {
                store.ko_dispatch(.analytics(.firePostLoginPipeline))
            }
            completion(result)
        }
    }

    // MARK: - manualLogin

    private func ko_performManualLogin(inviteCode: String?, store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_performGetConfig(store: store) { [weak self] success in
            guard let self = self, success else {
                completion(["result": false, "msg": ""])
                return
            }

            if let code = inviteCode, !code.isEmpty {
                self.ko_performInviteCodeLogin(code: code, store: store, completion: completion)
            } else {
                self.ko_performOAuthLogin(store: store, completion: completion)
            }
        }
    }

    // MARK: - OAuth Login

    private func ko_performOAuthLogin(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        let params = ko_assembleOAuthParams()

        ko_network.ko_post(url: KoApp.default.ko_oauth, parameters: params) { [weak self] response in
            guard let self = self else { return }

            guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                store.ko_dispatch(.auth(.loginFailed(msg: response.ko_msg)))
                completion(["result": false, "msg": ""])
                return
            }

            let user = self.ko_buildUserFromLogin(loginData)
            self.ko_userRepo.ko_saveUser(user: user)
            self.ko_pushMiddleware?.ko_connectRemotePush()

            self.ko_performGetStrategy(store: store) { strategy in
                let ok = strategy["result"] as? Bool ?? false
                if ok {
                    store.ko_dispatch(.auth(.loginSuccess(loginData: loginData)))
                }
                completion(strategy)
            }
        }
    }

    private func ko_assembleOAuthParams() -> [String: Any] {
        var assembled: [String: Any] = [:]
        assembled["token"] = KoApp.default.ko_uuid
        assembled["oauthType"] = "6"
        assembled["isCR"] = "true"

        let riskParams = ko_network.ko_buildRiskParameters()
        let config = ko_configRepo.ko_getConfig()
        guard let riskConfig = config?["riskControlInfoConfig"] as? [String: Any],
              let kFactor = riskConfig["k_factor"] as? String,
              !kFactor.isEmpty else {
            return assembled
        }
        let encrypted = ko_network.ko_aes128Encrypt(data: riskParams, key: kFactor)
        if !encrypted.isEmpty {
            assembled["info"] = encrypted
        }
        return assembled
    }

    // MARK: - Invite Code Login

    private func ko_performInviteCodeLogin(code: String, store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        let executeLogin: () -> Void = { [weak self] in
            guard let self = self else {
                completion(["result": false, "msg": ""])
                return
            }

            var params: [String: Any] = [:]
            params["code"] = code
            params["type"] = "2"
            params["isCR"] = code == KoApp.default.ko_defaultInviteCode ? "true" : "false"

            self.ko_network.ko_post(url: KoApp.default.ko_inviteCodeLogin, parameters: params) { [weak self] response in
                guard let self = self else { return }

                guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                    store.ko_dispatch(.auth(.loginFailed(msg: response.ko_msg)))
                    let msg = response.ko_code < 0 ? "" : response.ko_msg
                    completion(["result": false, "msg": msg])
                    return
                }

                let user = self.ko_buildUserFromLogin(loginData)
                self.ko_userRepo.ko_saveUser(user: user)
                self.ko_pushMiddleware?.ko_connectRemotePush()

                self.ko_performGetStrategy(store: store) { strategy in
                    let ok = strategy["result"] as? Bool ?? false
                    if ok {
                        store.ko_dispatch(.auth(.loginSuccess(loginData: loginData)))
                    }
                    completion(strategy)
                }
            }
        }

        if KoApp.default.ko_encKey.isEmpty {
            ko_performGetConfig(store: store) { success in
                guard success else {
                    completion(["result": false, "msg": ""])
                    return
                }
                executeLogin()
            }
        } else {
            executeLogin()
        }
    }

    // MARK: - Bind Invite Code

    private func ko_performBindInviteCode(parameters: [String: String], store: KoAppStore, completion: @escaping (String) -> Void) {
        let defaultCode = KoApp.default.ko_defaultInviteCode
        let code = parameters["code"] ?? ""

        if code == defaultCode {
            completion("Bind Failed".ko_localized)
            return
        }

        let fromA = parameters["source"] == "2"
        if fromA {
            ko_showHud?()
        }

        let requestParams: [String: Any] = [
            "invitationCode": code,
            "invitationType": "5",
            "fillType": parameters["fillType"] ?? "0",
            "source": parameters["source"] ?? "1"
        ]

        ko_network.ko_post(url: KoApp.default.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }

            let bindSuccess = self.ko_evaluateBindResponse(response)

            self.ko_performGetStrategy(store: store) { [weak self] _ in
                guard let self = self else { return }

                self.ko_resolveBindUIAction(["fromA": fromA, "success": bindSuccess])

                if bindSuccess {
                    completion("")
                } else if response.ko_msg.isEmpty {
                    completion("Bind Failed".ko_localized)
                } else {
                    completion(response.ko_msg)
                }
            }
        }
    }

    private func ko_evaluateBindResponse(_ response: KoResponseModel) -> Bool {
        guard response.ko_isSuccess(),
              let data = response.ko_data as? [String: Any],
              let isSuccess = data["isSuccess"] as? Bool else {
            return false
        }
        return isSuccess
    }

    private func ko_resolveBindUIAction(_ context: [String: Any]) {
        let fromA = context["fromA"] as? Bool ?? false
        let success = context["success"] as? Bool ?? false

        var map: [String: Any] = [:]
        map["strategyData"] = KoApp.default.ko_strategy ?? [:]
        if !success {
            map["failure"] = "1"
        }

        if fromA {
            ko_dismissHud?()
            if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                ko_switchToWebView?(nil)
            }
        } else {
            if !KoApp.default.ko_inWeb {
                if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                    ko_switchToWebView?(map)
                }
            } else {
                ko_postBindNotification?(map)
            }
        }
    }

    // MARK: - Login Success Handler

    private func ko_handleLoginSuccess(loginData: [String: Any], store: KoAppStore) {
        let user = ko_buildUserFromLogin(loginData)
        ko_userRepo.ko_saveUser(user: user)
        ko_dismissHud?()
        store.ko_dispatch(.analytics(.firePostLoginPipeline))
    }

    private func ko_buildUserFromLogin(_ loginData: [String: Any]) -> KoUser {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
    }

    // MARK: - Logout

    private func ko_handleLogout(store: KoAppStore) {
        ko_userRepo.ko_clearUser()
    }
}
