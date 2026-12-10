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
        } else if case .config(let configAction) = action {
            ko_handleConfig(action: configAction, store: store, next: next)
        } else {
            next(action)
        }
    }

    // MARK: - Auth Action Handling

    private func ko_handleAuth(action: KoAuthAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        if case .autoLogin(let completion) = action {
            ko_performAutoLogin(store: store, completion: completion)
            return
        }
        if case .manualLogin(let inviteCode, let completion) = action {
            ko_performManualLogin(inviteCode: inviteCode, store: store, completion: completion)
            return
        }
        if case .inviteCodeLogin(let code, let completion) = action {
            ko_performInviteCodeLogin(code: code, store: store, completion: completion)
            return
        }
        if case .bindInviteCode(let parameters, let completion) = action {
            ko_performBindInviteCode(parameters: parameters, store: store, completion: completion)
            return
        }
        if case .loginSuccess(let loginData) = action {
            ko_handleLoginSuccess(loginData: loginData, store: store)
        } else if case .logout = action {
            ko_handleLogout(store: store)
        } else if case .clearSession = action {
            ko_userRepo.ko_clearUser()
        }
        next(.auth(action))
    }

    // MARK: - Config Action Handling

    private func ko_handleConfig(action: KoConfigAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        if ko_tryDispatchConfigRequest(action: action, store: store) {
            return
        }
        ko_applyConfigResult(action: action, store: store)
        next(.config(action))
    }

    /// 分发配置异步请求
    private func ko_tryDispatchConfigRequest(action: KoConfigAction, store: KoAppStore) -> Bool {
        if case .getConfig(let completion) = action {
            ko_performGetConfig(store: store, completion: completion)
            return true
        }
        if case .getStrategy(let completion) = action {
            ko_performGetStrategy(store: store, completion: completion)
            return true
        }
        return false
    }

    /// 应用配置同步结果到仓库
    private func ko_applyConfigResult(action: KoConfigAction, store: KoAppStore) {
        if case .configLoaded(let config, let encConfig, let encKey) = action {
            ko_configRepo.ko_saveConfig(config: config)
            ko_configRepo.ko_saveEncConfig(encConfig: encConfig)
            KoApp.default.ko_encKey = encKey
            ko_configRepo.ko_parseConfigItems(config: config)
        } else if case .strategyLoaded(let strategy) = action {
            ko_configRepo.ko_saveStrategy(strategy: strategy)
        } else if case .updateLanguage(let code) = action {
            KoLanguageManager.ko_setLanguage(code: code)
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
            defer { self.ko_isGetConfig = false }

            let completions = self.ko_getConfigCompletions
            self.ko_getConfigCompletions.removeAll()

            guard response.ko_isSuccess(),
                  let payload = response.ko_data as? [String: String],
                  let decoded = self.ko_decryptConfigPayload(payload: payload) else {
                completions.forEach { $0(false) }
                store.ko_dispatch(.config(.configFailed))
                return
            }

            store.ko_dispatch(.config(.configLoaded(config: decoded.config, encConfig: decoded.encConfig, encKey: decoded.encKey)))
            completions.forEach { $0(true) }
        }
    }

    /// 解密配置载荷并返回解码后的配置元组
    private func ko_decryptConfigPayload(payload: [String: String]) -> (config: [String: Any], encConfig: [String: String], encKey: String)? {
        guard let k3 = ko_crypto.ko_base64Decode(string: payload["k3"]),
              let k2 = ko_crypto.ko_base64Decode(string: payload["k2"]),
              var k4Decoded = ko_crypto.ko_base64Decode(string: payload["k4"]) else {
            return nil
        }
        let compositeKey = k2 + k3
        k4Decoded = k4Decoded.replacingOccurrences(of: "\r\n", with: "")
        guard let configJSON = ko_crypto.ko_aesDecryptToJSON(string: k4Decoded, key: compositeKey) else {
            return nil
        }
        return (config: configJSON, encConfig: payload, encKey: compositeKey)
    }

    // MARK: - getStrategy

    private func ko_performGetStrategy(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { [weak self] response in
            guard response.ko_isSuccess(), let data = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": ""])
                return
            }
            store.ko_dispatch(.config(.strategyLoaded(strategy: data)))
            self?.ko_refreshWebIndex(strategy: data)
            completion(["result": true, "msg": ""])
        }
    }

    /// 根据策略数据刷新Web首页地址
    private func ko_refreshWebIndex(strategy: [String: Any]) {
        guard let strategyData = strategy["data"] as? [String: Any] else { return }
        var didTryUrl2 = false
        if let url2 = strategyData["webIndexUrl2"] as? String, !url2.isEmpty,
           var components = URLComponents(string: KoApp.default.ko_appWebUrl) {
            didTryUrl2 = true
            var segments = components.path.split(separator: "/").map(String.init)
            if !segments.isEmpty {
                segments[segments.count - 1] = url2
                components.path = "/" + segments.joined(separator: "/") + "/"
                KoApp.default.ko_webIndexUrl = components.url?.absoluteString
            }
        }
        if !didTryUrl2, let url = strategyData["webIndexUrl"] as? String, !url.isEmpty {
            KoApp.default.ko_webIndexUrl = url
        }
    }

    // MARK: - autoLogin

    private func ko_performAutoLogin(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        guard ko_userRepo.ko_isLoggedIn() else {
            completion(["result": false, "msg": ""])
            return
        }

        ko_performGetConfig(store: store) { [weak self] success in
            guard let self = self, success else {
                completion(["result": false, "msg": ""])
                return
            }
            self.ko_pushMiddleware?.ko_connectRemotePush()
            self.ko_completeAutoLogin(store: store, handler: completion)
        }
    }

    /// 自动登录的策略获取与分析触发阶段
    private func ko_completeAutoLogin(store: KoAppStore, handler: @escaping ([String: Any]) -> Void) {
        ko_performGetStrategy(store: store) { result in
            if result["result"] as? Bool ?? false {
                store.ko_dispatch(.analytics(.firePostLoginPipeline))
            }
            handler(result)
        }
    }

    // MARK: - manualLogin

    private func ko_performManualLogin(inviteCode: String?, store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_performGetConfig(store: store) { [weak self] success in
            guard let self = self, success else {
                completion(["result": false, "msg": ""])
                return
            }
            let effectiveCode = (inviteCode ?? "").isEmpty ? nil : inviteCode
            if let code = effectiveCode {
                self.ko_performInviteCodeLogin(code: code, store: store, completion: completion)
                return
            }
            self.ko_performOAuthLogin(store: store, completion: completion)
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

            self.ko_persistLoginData(loginData)
            self.ko_pushMiddleware?.ko_connectRemotePush()

            self.ko_performGetStrategy(store: store) { strategy in
                if strategy["result"] as? Bool ?? false {
                    store.ko_dispatch(.auth(.loginSuccess(loginData: loginData)))
                }
                completion(strategy)
            }
        }
    }

    /// 组装OAuth请求参数含风控加密
    private func ko_assembleOAuthParams() -> [String: Any] {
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
        return params
    }

    // MARK: - Invite Code Login

    private func ko_performInviteCodeLogin(code: String, store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        let ensureConfig: (@escaping (Bool) -> Void) -> Void = { [weak self] done in
            if KoApp.default.ko_encKey.isEmpty {
                guard let self = self else {
                    done(false)
                    return
                }
                self.ko_performGetConfig(store: store, completion: done)
            } else {
                done(true)
            }
        }

        ensureConfig { [weak self] ready in
            guard let self = self, ready else {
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

                self.ko_persistLoginData(loginData)
                self.ko_pushMiddleware?.ko_connectRemotePush()

                self.ko_performGetStrategy(store: store) { strategy in
                    if strategy["result"] as? Bool ?? false {
                        store.ko_dispatch(.auth(.loginSuccess(loginData: loginData)))
                    }
                    completion(strategy)
                }
            }
        }
    }

    // MARK: - Bind Invite Code

    private func ko_performBindInviteCode(parameters: [String: String], store: KoAppStore, completion: @escaping (String) -> Void) {
        let defaultCode = KoApp.default.ko_defaultInviteCode
        let code = parameters["code"] ?? ""

        guard code != defaultCode else {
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

            var bindOk = false
            if response.ko_isSuccess() {
                if let data = response.ko_data as? [String: Any] {
                    bindOk = data["isSuccess"] as? Bool ?? false
                }
            }
            let errorMsg = response.ko_msg

            self.ko_performGetStrategy(store: store) { [weak self] _ in
                guard let self = self else { return }

                var map: [String: Any] = [:]
                map["strategyData"] = KoApp.default.ko_strategy ?? [:]
                if !bindOk {
                    map["failure"] = "1"
                }

                self.ko_resolveBindUI(context: ["fromA": fromA, "map": map])

                if bindOk {
                    completion("")
                } else {
                    completion(errorMsg.isEmpty ? "Bind Failed".ko_localized : errorMsg)
                }
            }
        }
    }

    /// 根据绑定上下文处理UI跳转逻辑
    private func ko_resolveBindUI(context: [String: Any]) {
        let fromA = context["fromA"] as? Bool ?? false
        let map = context["map"] as? [String: Any]
        if fromA {
            ko_dismissHud?()
            if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                ko_switchToWebView?(nil)
            }
            return
        }
        if !KoApp.default.ko_inWeb {
            if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                ko_switchToWebView?(map)
            }
        } else {
            ko_postBindNotification?(map)
        }
    }

    // MARK: - Login Success Handler

    private func ko_handleLoginSuccess(loginData: [String: Any], store: KoAppStore) {
        ko_persistLoginData(loginData)
        ko_dismissHud?()
        store.ko_dispatch(.analytics(.firePostLoginPipeline))
    }

    /// 从登录响应中提取并持久化用户数据
    private func ko_persistLoginData(_ loginData: [String: Any]) {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        let user = KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
        ko_userRepo.ko_saveUser(user: user)
    }

    // MARK: - Logout

    private func ko_handleLogout(store: KoAppStore) {
        ko_userRepo.ko_clearUser()
    }
}
