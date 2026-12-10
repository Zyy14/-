//
//  KoAuthenticateUseCase.swift
//  Runner
//
//  认证用例：原 KoAuthService 编排逻辑迁入此处，仅依赖端口。
//

import Foundation

/// 登录请求上下文，聚合 URL 与参数
private struct KoLoginContext {
    let url: String
    let parameters: [String: Any]
}

/// 绑定结果处理上下文
private struct KoBindContext {
    let success: Bool
    let fromA: Bool
    let errorMsg: String
}

public class KoAuthenticateUseCase {

    private let ko_http: KoHttpPostingPort
    private let ko_session: KoUserSessionPort
    private let ko_config: KoConfigFetchingPort
    private let ko_crypto: KoLoginCryptoPort
    private let ko_appState: KoApplicationStateReadingPort
    private weak var ko_navigate: KoRootWindowNavigatingPort?
    private weak var ko_hud: KoHudPresentingPort?
    private let ko_push: KoRemotePushConnectingPort
    private weak var ko_bindNotify: KoBindInviteNotificationPort?

    public init(
        httpPosting: KoHttpPostingPort,
        session: KoUserSessionPort,
        config: KoConfigFetchingPort,
        crypto: KoLoginCryptoPort,
        appState: KoApplicationStateReadingPort,
        navigate: KoRootWindowNavigatingPort,
        hud: KoHudPresentingPort,
        push: KoRemotePushConnectingPort,
        bindNotify: KoBindInviteNotificationPort
    ) {
        self.ko_http = httpPosting
        self.ko_session = session
        self.ko_config = config
        self.ko_crypto = crypto
        self.ko_appState = appState
        self.ko_navigate = navigate
        self.ko_hud = hud
        self.ko_push = push
        self.ko_bindNotify = bindNotify
    }

    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        guard ko_session.ko_isLoggedIn() else {
            completion(["result": false, "msg": ""])
            return
        }
        ko_config.ko_getConfig { [weak self] success in
            guard let self else { return }
            if success {
                self.ko_push.ko_connectRemotePush()
                self.ko_config.ko_getStrategy(completion: completion)
            } else {
                completion(["result": false, "msg": ""])
            }
        }
        */
        let failureResult: [String: Any] = ["result": false, "msg": ""]
        let isLoggedIn = ko_session.ko_isLoggedIn()
        guard isLoggedIn else {
            completion(failureResult)
            return
        }
        ko_config.ko_getConfig { [weak self] configLoaded in
            guard let self else { return }
            let actions: [Bool: () -> Void] = [
                true: { [weak self] in
                    guard let self else { return }
                    self.ko_push.ko_connectRemotePush()
                    self.ko_config.ko_getStrategy(completion: completion)
                },
                false: { completion(failureResult) }
            ]
            (actions[configLoaded] ?? actions[false]!)()
        }
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        ko_config.ko_getConfig { [weak self] success in
            guard let self else { return }
            guard success else {
                completion(["result": false, "msg": ""])
                return
            }
            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
        */
        ko_config.ko_getConfig { [weak self] loaded in
            guard let self else { return }
            self.ko_dispatchLoginAfterConfig(loaded: loaded, inviteCode: inviteCode, completion: completion)
        }
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        /* 原实现保留：
        let code = parameters["code"] ?? ""
        if code == ko_appState.ko_defaultInviteCode {
            completion("Bind Failed".ko_localized)
            return
        }
        let fromA = parameters["source"] == "2"
        if fromA {
            ko_hud?.ko_showHud()
        }
        let requestParams = ko_bindRequestParameters(parameters: parameters, invitationCode: code)
        let bindPath = ko_appState.ko_inviteCodeBind
        ko_http.ko_post(url: bindPath, parameters: requestParams) { [weak self] response in
            guard let self else { return }
            let success = self.ko_parseBindSuccess(from: response)
            self.ko_handleBindResult(success: success, fromA: fromA, errorMsg: response.ko_msg, completion: completion)
        }
        */
        let code = parameters["code"] ?? ""
        guard code != ko_appState.ko_defaultInviteCode else {
            completion("Bind Failed".ko_localized)
            return
        }
        let fromA = parameters["source"] == "2"
        ko_prepareBindHudIfNeeded(fromA: fromA)
        let requestParams = ko_bindRequestParameters(parameters: parameters, invitationCode: code)
        ko_http.ko_post(url: ko_appState.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self else { return }
            let ctx = KoBindContext(
                success: self.ko_parseBindSuccess(from: response),
                fromA: fromA,
                errorMsg: response.ko_msg
            )
            self.ko_handleBindResult(ctx: ctx, completion: completion)
        }
    }
}

private extension KoAuthenticateUseCase {

    /// 配置加载后决定是否继续登录
    func ko_dispatchLoginAfterConfig(loaded: Bool, inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        guard loaded else {
            completion(["result": false, "msg": ""])
            return
        }
        ko_performLogin(inviteCode: inviteCode, completion: completion)
    }

    /// 按需显示 HUD
    func ko_prepareBindHudIfNeeded(fromA: Bool) {
        guard fromA else { return }
        ko_hud?.ko_showHud()
    }

    func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        let spec = ko_loginRequestSpec(inviteCode: inviteCode)
        ko_http.ko_post(url: spec.url, parameters: spec.parameters) { [weak self] response in
            guard let self else { return }
            guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": response.ko_msg])
                return
            }
            self.ko_handleLoginSuccess(loginData: loginData, completion: completion)
        }
        */
        let ctx = ko_buildLoginContext(inviteCode: inviteCode)
        ko_http.ko_post(url: ctx.url, parameters: ctx.parameters) { [weak self] response in
            guard let self else { return }
            let parsed = response.ko_isSuccess() ? (response.ko_data as? [String: Any]) : nil
            guard let loginData = parsed else {
                completion(["result": false, "msg": response.ko_msg])
                return
            }
            self.ko_handleLoginSuccess(loginData: loginData, completion: completion)
        }
    }

    /// 构建登录上下文（替代 ko_loginRequestSpec，返回 struct 而非 tuple）
    func ko_buildLoginContext(inviteCode: String?) -> KoLoginContext {
        /* 原实现保留：
        func ko_loginRequestSpec(inviteCode: String?) -> (url: String, parameters: [String: Any]) {
            if let code = inviteCode, !code.isEmpty {
                var parameters: [String: Any] = [:]
                parameters["code"] = code
                parameters["type"] = "2"
                parameters["isCR"] = code == ko_appState.ko_defaultInviteCode ? "true" : "false"
                return (ko_appState.ko_inviteCodeLogin, parameters)
            }
            var parameters: [String: Any] = [:]
            parameters["token"] = ko_appState.ko_uuid
            parameters["oauthType"] = "6"
            parameters["isCR"] = "true"
            if let info = ko_optionalRiskEncryptedInfo() {
                parameters["info"] = info
            }
            return (ko_appState.ko_oauth, parameters)
        }
        */
        if let code = inviteCode, !code.isEmpty {
            let isCR = (code == ko_appState.ko_defaultInviteCode) ? "true" : "false"
            return KoLoginContext(
                url: ko_appState.ko_inviteCodeLogin,
                parameters: ["code": code, "type": "2", "isCR": isCR]
            )
        }
        var params: [String: Any] = [
            "token": ko_appState.ko_uuid,
            "oauthType": "6",
            "isCR": "true"
        ]
        ko_optionalRiskEncryptedInfo().map { params["info"] = $0 }
        return KoLoginContext(url: ko_appState.ko_oauth, parameters: params)
    }

    func ko_optionalRiskEncryptedInfo() -> String? {
        /* 原实现保留：
        guard let map = ko_appState.ko_config?["riskControlInfoConfig"] as? [String: Any],
              let encryptKey = map["k_factor"] as? String else {
            return nil
        }
        let info = ko_crypto.ko_aes128Encrypt(data: ko_crypto.ko_buildRiskParameters(), key: encryptKey)
        return info.isEmpty ? nil : info
        */
        let encryptKey = (ko_appState.ko_config?["riskControlInfoConfig"] as? [String: Any])?["k_factor"] as? String
        return encryptKey.flatMap { key -> String? in
            let encrypted = ko_crypto.ko_aes128Encrypt(data: ko_crypto.ko_buildRiskParameters(), key: key)
            return encrypted.isEmpty ? nil : encrypted
        }
    }

    func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        let user = KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
        ko_session.ko_saveUser(user: user)
        ko_push.ko_connectRemotePush()
        ko_config.ko_getStrategy(completion: completion)
        */
        let userInfo = loginData["userInfo"] as? [String: Any]
        let user = KoUser(
            userId: (userInfo?["userId"] as? String) ?? "",
            token: (loginData["token"] as? String) ?? "",
            userInfo: userInfo,
            isNewUser: ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        )
        [ko_session.ko_saveUser, { [weak self] _ in self?.ko_push.ko_connectRemotePush() }].forEach { $0(user) }
        ko_config.ko_getStrategy(completion: completion)
    }

    func ko_bindRequestParameters(parameters: [String: String], invitationCode: String) -> [String: Any] {
        let base: [String: Any] = [
            "invitationCode": invitationCode,
            "invitationType": "5"
        ]
        let extra: [String: Any] = [
            "fillType": parameters["fillType"] ?? "0",
            "source": parameters["source"] ?? "1"
        ]
        return base.merging(extra) { _, new in new }
    }

    func ko_parseBindSuccess(from response: KoNetworkResponse) -> Bool {
        /* 原实现保留：
        if response.ko_isSuccess(), let data = response.ko_data as? [String: Any], let isSuccess = data["isSuccess"] as? Bool {
            return isSuccess
        }
        return false
        */
        guard response.ko_isSuccess() else { return false }
        return (response.ko_data as? [String: Any]).flatMap { $0["isSuccess"] as? Bool } ?? false
    }

    /// 接收 KoBindContext 替代多参数，走 Pipeline 处理绑定结果
    func ko_handleBindResult(ctx: KoBindContext, completion: @escaping (String) -> Void) {
        /* 原实现保留：
        func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
            ko_config.ko_getStrategy { [weak self] _ in
                guard let self else { return }
                let map = self.ko_bindResultUserInfoMap(success: success)
                self.ko_applyBindNavigationOrNotify(fromA: fromA, map: map)
                self.ko_completeBind(success: success, errorMsg: errorMsg, completion: completion)
            }
        }
        */
        ko_config.ko_getStrategy { [weak self] _ in
            guard let self else { return }
            let map = self.ko_bindResultUserInfoMap(success: ctx.success)
            self.ko_applyBindNavigationOrNotify(fromA: ctx.fromA, map: map)
            self.ko_completeBind(success: ctx.success, errorMsg: ctx.errorMsg, completion: completion)
        }
    }

    func ko_bindResultUserInfoMap(success: Bool) -> [String: Any] {
        /* 原实现保留：
        var map: [String: Any] = [:]
        map["strategyData"] = ko_appState.ko_strategy ?? [:]
        if !success {
            map["failure"] = "1"
        }
        return map
        */
        let base: [String: Any] = ["strategyData": ko_appState.ko_strategy ?? [:]]
        let failurePatch: [String: Any] = success ? [:] : ["failure": "1"]
        return base.merging(failurePatch) { _, new in new }
    }

    func ko_applyBindNavigationOrNotify(fromA: Bool, map: [String: Any]) {
        /* 原实现保留：
        if fromA {
            ko_hud?.ko_dismissHud()
            if let isApp = ko_appState.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                ko_navigate?.ko_switchToWebView(bindMap: nil)
            }
            return
        }
        if !ko_appState.ko_inWeb {
            if let isApp = ko_appState.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                ko_navigate?.ko_switchToWebView(bindMap: map)
            }
        } else {
            ko_bindNotify?.ko_postBindInviteCodeNotification(userInfo: map)
        }
        */
        let isReviewPkg = ko_appState.ko_strategy?["isReviewPkg"] as? Bool ?? true
        if fromA {
            ko_hud?.ko_dismissHud()
            if !isReviewPkg { ko_navigate?.ko_switchToWebView(bindMap: nil) }
            return
        }
        let inWeb = ko_appState.ko_inWeb
        switch inWeb {
        case false where !isReviewPkg:
            ko_navigate?.ko_switchToWebView(bindMap: map)
        case true:
            ko_bindNotify?.ko_postBindInviteCodeNotification(userInfo: map)
        default:
            break
        }
    }

    func ko_completeBind(success: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        /* 原实现保留：
        if success {
            completion("")
        } else if errorMsg.isEmpty {
            completion("Bind Failed".ko_localized)
        } else {
            completion(errorMsg)
        }
        */
        let resultMsg: String = {
            guard !success else { return "" }
            return errorMsg.isEmpty ? "Bind Failed".ko_localized : errorMsg
        }()
        completion(resultMsg)
    }
}
