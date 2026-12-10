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
            next(.auth(action))

        case .loginFailed(let msg):
            next(.auth(action))

        case .logout:
            ko_handleLogout(store: store)
            next(.auth(action))

        case .clearSession:
            ko_userRepo.ko_clearUser()
            next(.auth(action))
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
            ko_configRepo.ko_saveConfig(config: config)
            ko_configRepo.ko_saveEncConfig(encConfig: encConfig)
            KoApp.default.ko_encKey = encKey
            ko_configRepo.ko_parseConfigItems(config: config)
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

            defer {
                self.ko_isGetConfig = false
            }

            guard response.ko_isSuccess(),
                  let data = response.ko_data as? [String: String] else {
                let completions = self.ko_getConfigCompletions
                self.ko_getConfigCompletions.removeAll()
                for block in completions {
                    block(false)
                }
                store.ko_dispatch(.config(.configFailed))
                return
            }

            guard let k3 = self.ko_crypto.ko_base64Decode(string: data["k3"]),
                  let k2 = self.ko_crypto.ko_base64Decode(string: data["k2"]),
                  var k4Decoded = self.ko_crypto.ko_base64Decode(string: data["k4"]) else {
                let completions = self.ko_getConfigCompletions
                self.ko_getConfigCompletions.removeAll()
                for block in completions {
                    block(false)
                }
                store.ko_dispatch(.config(.configFailed))
                return
            }

            let compositeKey = k2 + k3
            k4Decoded = k4Decoded.replacingOccurrences(of: "\r\n", with: "")

            guard let configJSON = self.ko_crypto.ko_aesDecryptToJSON(string: k4Decoded, key: compositeKey) else {
                let completions = self.ko_getConfigCompletions
                self.ko_getConfigCompletions.removeAll()
                for block in completions {
                    block(false)
                }
                store.ko_dispatch(.config(.configFailed))
                return
            }

            store.ko_dispatch(.config(.configLoaded(config: configJSON, encConfig: data, encKey: compositeKey)))

            let completions = self.ko_getConfigCompletions
            self.ko_getConfigCompletions.removeAll()
            for block in completions {
                block(true)
            }
        }
    }

    // MARK: - getStrategy

    private func ko_performGetStrategy(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { response in
            if response.ko_isSuccess(), let data = response.ko_data as? [String: Any] {
                store.ko_dispatch(.config(.strategyLoaded(strategy: data)))

                if let strategyData = data["data"] as? [String: Any] {
                    if let url2 = strategyData["webIndexUrl2"] as? String, !url2.isEmpty,
                       var components = URLComponents(string: KoApp.default.ko_appWebUrl) {
                        var segments = components.path.split(separator: "/").map(String.init)
                        if !segments.isEmpty {
                            segments[segments.count - 1] = url2
                            components.path = "/" + segments.joined(separator: "/") + "/"
                            KoApp.default.ko_webIndexUrl = components.url?.absoluteString
                        }
                    } else if let url = strategyData["webIndexUrl"] as? String, !url.isEmpty {
                        KoApp.default.ko_webIndexUrl = url
                    }
                }

                completion(["result": true, "msg": ""])
            } else {
                completion(["result": false, "msg": ""])
            }
        }
    }

    // MARK: - autoLogin

    private func ko_performAutoLogin(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        guard ko_userRepo.ko_isLoggedIn() else {
            completion(["result": false, "msg": ""])
            return
        }

        let fail: () -> Void = { completion(["result": false, "msg": ""]) }

        ko_performGetConfig(store: store) { [weak self] success in
            guard let self = self, success else { fail(); return }

            self.ko_pushMiddleware?.ko_connectRemotePush()

            self.ko_performGetStrategy(store: store) { result in
                let success = result["result"] as? Bool ?? false
                if success {
                    store.ko_dispatch(.analytics(.firePostLoginPipeline))
                }
                completion(result)
            }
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
        var params: [String: Any] = [:]
        params["token"] = KoApp.default.ko_uuid
        params["oauthType"] = "6"
        params["isCR"] = "true"

        let riskParams = ko_network.ko_buildRiskParameters()
        let config = ko_configRepo.ko_getConfig()
        if let riskConfig = (config?["riskControlInfoConfig"] as? [String: Any]),
           let kFactor = riskConfig["k_factor"] as? String,
           !kFactor.isEmpty {
            let encrypted = ko_network.ko_aes128Encrypt(data: riskParams, key: kFactor)
            if !encrypted.isEmpty {
                params["info"] = encrypted
            }
        }

        ko_network.ko_post(url: KoApp.default.ko_oauth, parameters: params) { [weak self] response in
            guard let self = self else { return }

            if response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] {
                let token = (loginData["token"] as? String) ?? ""
                let userInfo = loginData["userInfo"] as? [String: Any]
                let userId = (userInfo?["userId"] as? String) ?? ""
                let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
                let user = KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
                self.ko_userRepo.ko_saveUser(user: user)
                self.ko_pushMiddleware?.ko_connectRemotePush()

                self.ko_performGetStrategy(store: store) { strategy in
                    let success = strategy["result"] as? Bool ?? false
                    if success {
                        store.ko_dispatch(.auth(.loginSuccess(loginData: loginData)))
                    }
                    completion(strategy)
                }
            } else {
                store.ko_dispatch(.auth(.loginFailed(msg: response.ko_msg)))
                completion(["result": false, "msg": ""])
            }
        }
    }

    // MARK: - Invite Code Login

    private func ko_performInviteCodeLogin(code: String, store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        let configReady: (Bool) -> Void = { [weak self] success in
            guard let self = self, success else {
                completion(["result": false, "msg": ""])
                return
            }

            var params: [String: Any] = [:]
            params["code"] = code
            params["type"] = "2"
            params["isCR"] = code == KoApp.default.ko_defaultInviteCode ? "true" : "false"

            self.ko_network.ko_post(url: KoApp.default.ko_inviteCodeLogin, parameters: params) { [weak self] response in
                guard let self = self else { return }

                if response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] {
                    let token = (loginData["token"] as? String) ?? ""
                    let userInfo = loginData["userInfo"] as? [String: Any]
                    let userId = (userInfo?["userId"] as? String) ?? ""
                    let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
                    let user = KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
                    self.ko_userRepo.ko_saveUser(user: user)
                    self.ko_pushMiddleware?.ko_connectRemotePush()

                    self.ko_performGetStrategy(store: store) { strategy in
                        let success = strategy["result"] as? Bool ?? false
                        if success {
                            store.ko_dispatch(.auth(.loginSuccess(loginData: loginData)))
                        }
                        completion(strategy)
                    }
                } else {
                    store.ko_dispatch(.auth(.loginFailed(msg: response.ko_msg)))
                    let msg = response.ko_code < 0 ? "" : response.ko_msg
                    completion(["result": false, "msg": msg])
                }
            }
        }

        if KoApp.default.ko_encKey.isEmpty {
            ko_performGetConfig(store: store, completion: configReady)
        } else {
            configReady(true)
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

            let success: Bool = {
                guard response.ko_isSuccess(),
                      let data = response.ko_data as? [String: Any],
                      let isSuccess = data["isSuccess"] as? Bool else {
                    return false
                }
                return isSuccess
            }()

            self.ko_performGetStrategy(store: store) { [weak self] _ in
                guard let self = self else { return }

                var map: [String: Any] = [:]
                map["strategyData"] = KoApp.default.ko_strategy ?? [:]
                if !success {
                    map["failure"] = "1"
                }

                if fromA {
                    self.ko_dismissHud?()
                    if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                        self.ko_switchToWebView?(nil)
                    }
                } else {
                    if !KoApp.default.ko_inWeb {
                        if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                            self.ko_switchToWebView?(map)
                        }
                    } else {
                        self.ko_postBindNotification?(map)
                    }
                }

                if success {
                    completion("")
                } else if response.ko_msg.isEmpty {
                    completion("Bind Failed".ko_localized)
                } else {
                    completion(response.ko_msg)
                }
            }
        }
    }

    // MARK: - Login Success Handler

    private func ko_handleLoginSuccess(loginData: [String: Any], store: KoAppStore) {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        let user = KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
        ko_userRepo.ko_saveUser(user: user)
        ko_dismissHud?()
        store.ko_dispatch(.analytics(.firePostLoginPipeline))
    }

    // MARK: - Logout

    private func ko_handleLogout(store: KoAppStore) {
        ko_userRepo.ko_clearUser()
    }
}
