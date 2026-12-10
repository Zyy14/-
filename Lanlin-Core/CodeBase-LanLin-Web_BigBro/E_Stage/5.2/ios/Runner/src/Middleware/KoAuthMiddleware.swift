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
        if case .auth(let authAction) = action {
            ko_handleAuth(action: authAction, store: store, next: next)
            return
        }
        if case .config(let configAction) = action {
            ko_handleConfig(action: configAction, store: store, next: next)
            return
        }
        next(action)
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

        default:
            ko_reduceAuthSideEffect(action: action, store: store)
            next(.auth(action))
        }
    }

    // 处理无需拦截的鉴权动作附带的本地副作用
    private func ko_reduceAuthSideEffect(action: KoAuthAction, store: KoAppStore) {
        switch action {
        case .loginSuccess(let loginData):
            ko_handleLoginSuccess(loginData: loginData, store: store)
        case .logout:
            ko_handleLogout(store: store)
        case .clearSession:
            ko_userRepo.ko_clearUser()
        default:
            break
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
            let persistPipeline: [() -> Void] = [
                { self.ko_configRepo.ko_saveConfig(config: config) },
                { self.ko_configRepo.ko_saveEncConfig(encConfig: encConfig) },
                { KoApp.default.ko_encKey = encKey },
                { self.ko_configRepo.ko_parseConfigItems(config: config) }
            ]
            persistPipeline.forEach { $0() }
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

        ko_getConfigCompletions.append(completion)
        guard !ko_isGetConfig else { return }
        ko_isGetConfig = true

        let params: [String: Any] = ["ver": 0]
        ko_network.ko_post(url: KoApp.default.ko_getConfig, parameters: params) { [weak self] response in
            guard let self = self else { return }
            defer { self.ko_isGetConfig = false }

            guard response.ko_isSuccess(),
                  let data = response.ko_data as? [String: String],
                  let k3 = self.ko_crypto.ko_base64Decode(string: data["k3"]),
                  let k2 = self.ko_crypto.ko_base64Decode(string: data["k2"]),
                  let k4 = self.ko_crypto.ko_base64Decode(string: data["k4"]) else {
                self.ko_flushConfigWaiters(success: false)
                store.ko_dispatch(.config(.configFailed))
                return
            }

            let compositeKey = k2 + k3
            let cleanedK4 = k4.replacingOccurrences(of: "\r\n", with: "")

            guard let configJSON = self.ko_crypto.ko_aesDecryptToJSON(string: cleanedK4, key: compositeKey) else {
                self.ko_flushConfigWaiters(success: false)
                store.ko_dispatch(.config(.configFailed))
                return
            }

            store.ko_dispatch(.config(.configLoaded(config: configJSON, encConfig: data, encKey: compositeKey)))
            self.ko_flushConfigWaiters(success: true)
        }
    }

    // 排空等待队列并把结果广播给全部排队方
    private func ko_flushConfigWaiters(success: Bool) {
        let pending = ko_getConfigCompletions
        ko_getConfigCompletions.removeAll()
        pending.forEach { $0(success) }
    }

    // MARK: - getStrategy

    private func ko_performGetStrategy(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { response in
            guard response.ko_isSuccess(), let data = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": ""])
                return
            }

            store.ko_dispatch(.config(.strategyLoaded(strategy: data)))

            let strategyData = data["data"] as? [String: Any]
            let url2 = (strategyData?["webIndexUrl2"] as? String) ?? ""
            if !url2.isEmpty,
               var components = URLComponents(string: KoApp.default.ko_appWebUrl) {
                var segments = components.path.split(separator: "/").map(String.init)
                if !segments.isEmpty {
                    segments[segments.count - 1] = url2
                    components.path = "/" + segments.joined(separator: "/") + "/"
                    KoApp.default.ko_webIndexUrl = components.url?.absoluteString
                }
            } else if let url = strategyData?["webIndexUrl"] as? String, !url.isEmpty {
                KoApp.default.ko_webIndexUrl = url
            }

            completion(["result": true, "msg": ""])
        }
    }

    // MARK: - autoLogin

    private func ko_performAutoLogin(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        guard ko_userRepo.ko_isLoggedIn() else {
            completion(["result": false, "msg": ""])
            return
        }

        ko_performGetConfig(store: store) { [weak self] ready in
            guard let self = self, ready else {
                completion(["result": false, "msg": ""])
                return
            }

            self.ko_pushMiddleware?.ko_connectRemotePush()
            self.ko_performGetStrategy(store: store) { result in
                if (result["result"] as? Bool) ?? false {
                    store.ko_dispatch(.analytics(.firePostLoginPipeline))
                }
                completion(result)
            }
        }
    }

    // MARK: - manualLogin

    private func ko_performManualLogin(inviteCode: String?, store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        let code = inviteCode ?? ""

        if !code.isEmpty {
            ko_performInviteCodeLogin(code: code, store: store, completion: completion)
            return
        }

        ko_performGetConfig(store: store) { [weak self] ready in
            guard let self = self, ready else {
                completion(["result": false, "msg": ""])
                return
            }
            self.ko_performOAuthLogin(store: store, completion: completion)
        }
    }

    // MARK: - OAuth Login

    private func ko_performOAuthLogin(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        var params: [String: Any] = [
            "token": KoApp.default.ko_uuid,
            "oauthType": "6",
            "isCR": "true"
        ]

        let riskConfig = ko_configRepo.ko_getConfig()?["riskControlInfoConfig"] as? [String: Any]
        let kFactor = (riskConfig?["k_factor"] as? String) ?? ""
        if !kFactor.isEmpty {
            let encrypted = ko_network.ko_aes128Encrypt(data: ko_network.ko_buildRiskParameters(), key: kFactor)
            if !encrypted.isEmpty {
                params["info"] = encrypted
            }
        }

        ko_network.ko_post(url: KoApp.default.ko_oauth, parameters: params) { [weak self] response in
            guard let self = self else { return }

            guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                store.ko_dispatch(.auth(.loginFailed(msg: response.ko_msg)))
                completion(["result": false, "msg": ""])
                return
            }

            let token = (loginData["token"] as? String) ?? ""
            let userInfo = loginData["userInfo"] as? [String: Any]
            let userId = (userInfo?["userId"] as? String) ?? ""
            let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
            self.ko_userRepo.ko_saveUser(user: KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister))
            self.ko_pushMiddleware?.ko_connectRemotePush()

            self.ko_performGetStrategy(store: store) { strategy in
                if (strategy["result"] as? Bool) ?? false {
                    store.ko_dispatch(.auth(.loginSuccess(loginData: loginData)))
                }
                completion(strategy)
            }
        }
    }

    // MARK: - Invite Code Login

    private func ko_performInviteCodeLogin(code: String, store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_performGetConfig(store: store) { [weak self] ready in
            guard let self = self, ready else {
                completion(["result": false, "msg": ""])
                return
            }

            var params: [String: Any] = [:]
            params["code"] = code
            params["type"] = "2"
            params["isCR"] = (code == KoApp.default.ko_defaultInviteCode) ? "true" : "false"

            self.ko_network.ko_post(url: KoApp.default.ko_inviteCodeLogin, parameters: params) { [weak self] response in
                guard let self = self else { return }

                guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                    store.ko_dispatch(.auth(.loginFailed(msg: response.ko_msg)))
                    let message = response.ko_code < 0 ? "" : response.ko_msg
                    completion(["result": false, "msg": message])
                    return
                }

                let userInfo = loginData["userInfo"] as? [String: Any]
                let newUser = KoUser(userId: (userInfo?["userId"] as? String) ?? "",
                                     token: (loginData["token"] as? String) ?? "",
                                     userInfo: userInfo,
                                     isNewUser: ((loginData["isFirstRegister"] as? Int) ?? 0) == 1)
                self.ko_userRepo.ko_saveUser(user: newUser)
                self.ko_pushMiddleware?.ko_connectRemotePush()

                self.ko_performGetStrategy(store: store) { strategy in
                    if (strategy["result"] as? Bool) ?? false {
                        store.ko_dispatch(.auth(.loginSuccess(loginData: loginData)))
                    }
                    completion(strategy)
                }
            }
        }
    }

    // MARK: - Bind Invite Code

    private func ko_performBindInviteCode(parameters: [String: String], store: KoAppStore, completion: @escaping (String) -> Void) {
        let code = parameters["code"] ?? ""

        if code == KoApp.default.ko_defaultInviteCode {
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

            var bound = false
            if response.ko_isSuccess(),
               let data = response.ko_data as? [String: Any],
               let flag = data["isSuccess"] as? Bool {
                bound = flag
            }

            self.ko_performGetStrategy(store: store) { [weak self] _ in
                guard let self = self else { return }

                var map: [String: Any] = ["strategyData": KoApp.default.ko_strategy ?? [:]]
                if !bound {
                    map["failure"] = "1"
                }

                self.ko_routeBindResult(fromA: fromA, map: map)

                if bound {
                    completion("")
                } else if response.ko_msg.isEmpty {
                    completion("Bind Failed".ko_localized)
                } else {
                    completion(response.ko_msg)
                }
            }
        }
    }

    // 依据来源与运行环境决定绑定完成后的页面跳转去向
    private func ko_routeBindResult(fromA: Bool, map: [String: Any]) {
        let notReview = (KoApp.default.ko_strategy?["isReviewPkg"] as? Bool) == false

        if fromA {
            ko_dismissHud?()
            if notReview {
                ko_switchToWebView?(nil)
            }
            return
        }

        if KoApp.default.ko_inWeb {
            ko_postBindNotification?(map)
        } else if notReview {
            ko_switchToWebView?(map)
        }
    }

    // MARK: - Login Success Handler

    private func ko_handleLoginSuccess(loginData: [String: Any], store: KoAppStore) {
        let info = loginData["userInfo"] as? [String: Any]
        let newUser = KoUser(userId: (info?["userId"] as? String) ?? "",
                             token: (loginData["token"] as? String) ?? "",
                             userInfo: info,
                             isNewUser: ((loginData["isFirstRegister"] as? Int) ?? 0) == 1)
        ko_userRepo.ko_saveUser(user: newUser)
        ko_dismissHud?()
        store.ko_dispatch(.analytics(.firePostLoginPipeline))
    }

    // MARK: - Logout

    private func ko_handleLogout(store: KoAppStore) {
        ko_userRepo.ko_clearUser()
    }
}
