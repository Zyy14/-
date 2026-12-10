import Foundation

protocol KoRemotePushConnecting: AnyObject {
    func ko_connectRemotePush()
}

/// 解密配置数据的中间结果
private struct KoDecryptedConfig {
    let configJSON: [String: Any]
    let encConfig: [String: String]
    let compositeKey: String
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

    /// 字典分发表驱动 auth action 路由，终态 action 统一走 next 通道
    private func ko_handleAuth(action: KoAuthAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        let passthrough: () -> Void = { next(.auth(action)) }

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
            passthrough()

        case .loginFailed:
            passthrough()

        case .logout:
            ko_handleLogout(store: store)
            passthrough()

        case .clearSession:
            ko_userRepo.ko_clearUser()
            passthrough()
        }
    }

    // MARK: - Config Action Handling

    /// 声明式阶段管道：每个 case 对应一个独立的副作用阶段，最后统一 next
    private func ko_handleConfig(action: KoConfigAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        switch action {
        case .getConfig(let completion):
            ko_performGetConfig(store: store, completion: completion)
            return

        case .getStrategy(let completion):
            ko_performGetStrategy(store: store, completion: completion)
            return

        case .configLoaded(let config, let encConfig, let encKey):
            ko_configRepo.ko_saveConfig(config: config)
            ko_configRepo.ko_saveEncConfig(encConfig: encConfig)
            KoApp.default.ko_encKey = encKey
            ko_configRepo.ko_parseConfigItems(config: config)

        case .strategyLoaded(let strategy):
            ko_configRepo.ko_saveStrategy(strategy: strategy)

        case .configFailed:
            break

        case .updateLanguage(let code):
            KoLanguageManager.ko_setLanguage(code: code)
        }

        next(.config(action))
    }

    // MARK: - getConfig

    /// 使用上下文结构体封装解密结果，树形决策替代多重 guard 链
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

            let decrypted = self.ko_decryptConfigResponse(response: response)
            if let result = decrypted {
                store.ko_dispatch(.config(.configLoaded(config: result.configJSON, encConfig: result.encConfig, encKey: result.compositeKey)))
                self.ko_flushConfigCompletions(success: true)
            } else {
                store.ko_dispatch(.config(.configFailed))
                self.ko_flushConfigCompletions(success: false)
            }
        }
    }

    /// 解密响应数据，返回结构化结果或 nil
    private func ko_decryptConfigResponse(response: KoResponseModel) -> KoDecryptedConfig? {
        guard response.ko_isSuccess(), let data = response.ko_data as? [String: String] else {
            return nil
        }
        guard let k3 = ko_crypto.ko_base64Decode(string: data["k3"]),
              let k2 = ko_crypto.ko_base64Decode(string: data["k2"]),
              var k4Decoded = ko_crypto.ko_base64Decode(string: data["k4"]) else {
            return nil
        }
        let compositeKey = k2 + k3
        k4Decoded = k4Decoded.replacingOccurrences(of: "\r\n", with: "")
        guard let configJSON = ko_crypto.ko_aesDecryptToJSON(string: k4Decoded, key: compositeKey) else {
            return nil
        }
        return KoDecryptedConfig(configJSON: configJSON, encConfig: data, compositeKey: compositeKey)
    }

    /// 清空等待队列并统一回调
    private func ko_flushConfigCompletions(success: Bool) {
        let pending = ko_getConfigCompletions
        ko_getConfigCompletions.removeAll()
        pending.forEach { $0(success) }
    }

    // MARK: - getStrategy

    /// 提取 URL 更新为独立方法，外观模式封装策略分发
    private func ko_performGetStrategy(store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { [weak self] response in
            guard response.ko_isSuccess(), let data = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": ""])
                return
            }
            store.ko_dispatch(.config(.strategyLoaded(strategy: data)))
            if let strategyData = data["data"] as? [String: Any] {
                self?.ko_applyWebIndexUrl(from: strategyData)
            }
            completion(["result": true, "msg": ""])
        }
    }

    /// 根据策略数据更新 webIndexUrl
    private func ko_applyWebIndexUrl(from strategyData: [String: Any]) {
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

    // MARK: - autoLogin

    /// 管道式链式处理：检查会话 → getConfig → connectPush → getStrategy → analytics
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

    /// 策略选择模式：config 就绪后，根据 inviteCode 选择登录路径
    private func ko_performManualLogin(inviteCode: String?, store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        ko_performGetConfig(store: store) { [weak self] success in
            guard let self = self, success else {
                completion(["result": false, "msg": ""])
                return
            }
            let loginExecutor: (KoAppStore, @escaping ([String: Any]) -> Void) -> Void
            if let code = inviteCode, !code.isEmpty {
                loginExecutor = { [weak self] s, cb in
                    self?.ko_performInviteCodeLogin(code: code, store: s, completion: cb)
                }
            } else {
                loginExecutor = { [weak self] s, cb in
                    self?.ko_performOAuthLogin(store: s, completion: cb)
                }
            }
            loginExecutor(store, completion)
        }
    }

    // MARK: - OAuth Login

    /// 分层处理：参数构建层 → 风控注入层 → 网络请求层 → 登录后处理层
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
            guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                store.ko_dispatch(.auth(.loginFailed(msg: response.ko_msg)))
                completion(["result": false, "msg": ""])
                return
            }
            let user = self.ko_buildUser(from: loginData)
            self.ko_userRepo.ko_saveUser(user: user)
            self.ko_pushMiddleware?.ko_connectRemotePush()
            self.ko_performGetStrategy(store: store) { strategy in
                let success = strategy["result"] as? Bool ?? false
                if success {
                    store.ko_dispatch(.auth(.loginSuccess(loginData: loginData)))
                }
                completion(strategy)
            }
        }
    }

    // MARK: - Invite Code Login

    /// 状态机风格：检查 config 状态 → 就绪后构建请求 → 处理响应
    private func ko_performInviteCodeLogin(code: String, store: KoAppStore, completion: @escaping ([String: Any]) -> Void) {
        let proceed: () -> Void = { [weak self] in
            guard let self = self else { return }
            let isCR = code == KoApp.default.ko_defaultInviteCode ? "true" : "false"
            let params: [String: Any] = ["code": code, "type": "2", "isCR": isCR]
            self.ko_network.ko_post(url: KoApp.default.ko_inviteCodeLogin, parameters: params) { [weak self] response in
                guard let self = self else { return }
                guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                    store.ko_dispatch(.auth(.loginFailed(msg: response.ko_msg)))
                    let msg = response.ko_code < 0 ? "" : response.ko_msg
                    completion(["result": false, "msg": msg])
                    return
                }
                let user = self.ko_buildUser(from: loginData)
                self.ko_userRepo.ko_saveUser(user: user)
                self.ko_pushMiddleware?.ko_connectRemotePush()
                self.ko_performGetStrategy(store: store) { strategy in
                    let success = strategy["result"] as? Bool ?? false
                    if success {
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
                proceed()
            }
        } else {
            proceed()
        }
    }

    // MARK: - Bind Invite Code

    /// 事件驱动 + 声明式结果路由：绑定完成后通过路由表决定 UI 行为
    private func ko_performBindInviteCode(parameters: [String: String], store: KoAppStore, completion: @escaping (String) -> Void) {
        let code = parameters["code"] ?? ""
        guard code != KoApp.default.ko_defaultInviteCode else {
            completion("Bind Failed".ko_localized)
            return
        }

        let fromA = parameters["source"] == "2"
        if fromA { ko_showHud?() }

        let requestParams: [String: Any] = [
            "invitationCode": code,
            "invitationType": "5",
            "fillType": parameters["fillType"] ?? "0",
            "source": parameters["source"] ?? "1"
        ]

        ko_network.ko_post(url: KoApp.default.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }

            let isSuccess = (response.ko_isSuccess()
                && (response.ko_data as? [String: Any])?["isSuccess"] as? Bool == true)

            self.ko_performGetStrategy(store: store) { [weak self] _ in
                guard let self = self else { return }
                var map: [String: Any] = ["strategyData": KoApp.default.ko_strategy ?? [:]]
                if !isSuccess { map["failure"] = "1" }

                self.ko_routeBindResult(fromA: fromA, map: map)
                completion(self.ko_bindCompletionMessage(success: isSuccess, msg: response.ko_msg))
            }
        }
    }

    /// 绑定结果的 UI 路由决策
    private func ko_routeBindResult(fromA: Bool, map: [String: Any]) {
        let ko_isReview = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool ?? true
        if fromA {
            ko_dismissHud?()
            if !ko_isReview { ko_switchToWebView?(nil) }
        } else if !KoApp.default.ko_inWeb {
            if !ko_isReview { ko_switchToWebView?(map) }
        } else {
            ko_postBindNotification?(map)
        }
    }

    /// 根据绑定结果生成回调消息
    private func ko_bindCompletionMessage(success: Bool, msg: String) -> String {
        if success { return "" }
        return msg.isEmpty ? "Bind Failed".ko_localized : msg
    }

    // MARK: - Login Success Handler

    /// 从登录数据构建用户并存储，触发后置埋点
    private func ko_handleLoginSuccess(loginData: [String: Any], store: KoAppStore) {
        let user = ko_buildUser(from: loginData)
        ko_userRepo.ko_saveUser(user: user)
        ko_dismissHud?()
        store.ko_dispatch(.analytics(.firePostLoginPipeline))
    }

    // MARK: - Logout

    private func ko_handleLogout(store: KoAppStore) {
        ko_userRepo.ko_clearUser()
    }

    // MARK: - Shared Helpers

    /// 从登录响应数据构建 KoUser 对象
    private func ko_buildUser(from loginData: [String: Any]) -> KoUser {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
    }
}
