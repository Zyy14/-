//
//  KoAuthenticateUseCase.swift
//  Runner
//
//  认证用例：原 KoAuthService 编排逻辑迁入此处，仅依赖端口。
//

import Foundation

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

    /// 自动登录：校验会话 → 拉取配置 → 连接推送 → 获取策略
    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let failureResult: [String: Any] = ["result": false, "msg": ""]
        guard ko_session.ko_isLoggedIn() else { completion(failureResult); return }

        ko_runAutoLoginPipeline(onFail: { completion(failureResult) }, onSuccess: completion)
    }

    /// 手动登录：拉取配置成功后执行登录请求
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_config.ko_getConfig { [weak self] success in
            guard let self else { return }
            let phases: [Bool: () -> Void] = [
                true: { self.ko_performLogin(inviteCode: inviteCode, completion: completion) },
                false: { completion(["result": false, "msg": ""]) }
            ]
            phases[success]?()
        }
    }

    /// 绑定邀请码：校验 → 可选HUD → 发起请求 → 处理结果
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let code = parameters["code"] ?? ""
        guard code != ko_appState.ko_defaultInviteCode else {
            completion("Bind Failed".ko_localized)
            return
        }
        let fromA = parameters["source"] == "2"
        ko_prepareBindRequest(parameters: parameters, code: code, fromA: fromA, completion: completion)
    }
}

private extension KoAuthenticateUseCase {

    // MARK: - Auto Login Pipeline

    /// 自动登录 pipeline：config → push → strategy
    func ko_runAutoLoginPipeline(onFail: @escaping () -> Void, onSuccess: @escaping ([String: Any]) -> Void) {
        ko_config.ko_getConfig { [weak self] success in
            guard let self else { return }
            guard success else { onFail(); return }
            self.ko_push.ko_connectRemotePush()
            self.ko_config.ko_getStrategy(completion: onSuccess)
        }
    }

    // MARK: - Manual Login

    func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let route = ko_resolveLoginRoute(inviteCode: inviteCode)
        guard let url = route["url"] as? String, let params = route["params"] as? [String: Any] else { return }
        ko_http.ko_post(url: url, parameters: params) { [weak self] response in
            guard let self else { return }
            guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": response.ko_msg])
                return
            }
            self.ko_handleLoginSuccess(loginData: loginData, completion: completion)
        }
    }

    /// 策略表分发：根据是否携带有效邀请码返回对应路由信息
    func ko_resolveLoginRoute(inviteCode: String?) -> [String: Any] {
        if let code = inviteCode, !code.isEmpty {
            let params: [String: Any] = [
                "code": code,
                "type": "2",
                "isCR": code == ko_appState.ko_defaultInviteCode ? "true" : "false"
            ]
            return ["url": ko_appState.ko_inviteCodeLogin, "params": params]
        }
        var oauthParams: [String: Any] = [
            "token": ko_appState.ko_uuid,
            "oauthType": "6",
            "isCR": "true"
        ]
        if let info = ko_optionalRiskEncryptedInfo() {
            oauthParams["info"] = info
        }
        return ["url": ko_appState.ko_oauth, "params": oauthParams]
    }

    func ko_optionalRiskEncryptedInfo() -> String? {
        guard let map = ko_appState.ko_config?["riskControlInfoConfig"] as? [String: Any],
              let encryptKey = map["k_factor"] as? String else {
            return nil
        }
        let info = ko_crypto.ko_aes128Encrypt(data: ko_crypto.ko_buildRiskParameters(), key: encryptKey)
        return info.isEmpty ? nil : info
    }

    func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let userInfo = loginData["userInfo"] as? [String: Any]
        let user = KoUser(
            userId: (userInfo?["userId"] as? String) ?? "",
            token: (loginData["token"] as? String) ?? "",
            userInfo: userInfo,
            isNewUser: ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        )
        ko_session.ko_saveUser(user: user)
        ko_push.ko_connectRemotePush()
        ko_config.ko_getStrategy(completion: completion)
    }

    // MARK: - Bind Invite Code

    /// HUD 前置 + 发起绑定请求
    func ko_prepareBindRequest(parameters: [String: String], code: String, fromA: Bool, completion: @escaping (String) -> Void) {
        if fromA { ko_hud?.ko_showHud() }
        let requestParams = ko_bindRequestParameters(parameters: parameters, invitationCode: code)
        ko_http.ko_post(url: ko_appState.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self else { return }
            let success = self.ko_parseBindSuccess(from: response)
            self.ko_handleBindResult(success: success, fromA: fromA, errorMsg: response.ko_msg, completion: completion)
        }
    }

    func ko_bindRequestParameters(parameters: [String: String], invitationCode: String) -> [String: Any] {
        [
            "invitationCode": invitationCode,
            "invitationType": "5",
            "fillType": parameters["fillType"] ?? "0",
            "source": parameters["source"] ?? "1"
        ]
    }

    func ko_parseBindSuccess(from response: KoNetworkResponse) -> Bool {
        if response.ko_isSuccess(), let data = response.ko_data as? [String: Any], let isSuccess = data["isSuccess"] as? Bool {
            return isSuccess
        }
        return false
    }

    /// 获取最新策略后，中介调度导航/通知/回调三项行为
    func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        ko_config.ko_getStrategy { [weak self] _ in
            guard let self else { return }
            let map = self.ko_bindResultUserInfoMap(success: success)
            let actions: [() -> Void] = [
                { self.ko_applyBindNavigationOrNotify(fromA: fromA, map: map) },
                { self.ko_completeBind(success: success, errorMsg: errorMsg, completion: completion) }
            ]
            actions.forEach { $0() }
        }
    }

    func ko_bindResultUserInfoMap(success: Bool) -> [String: Any] {
        var map: [String: Any] = ["strategyData": ko_appState.ko_strategy ?? [:]]
        if !success { map["failure"] = "1" }
        return map
    }

    /// 状态键索引分发：fromA / inWeb 组合决定导航或通知行为
    func ko_applyBindNavigationOrNotify(fromA: Bool, map: [String: Any]) {
        let isReviewPkg = ko_appState.ko_strategy?["isReviewPkg"] as? Bool ?? true
        if fromA {
            ko_hud?.ko_dismissHud()
            if !isReviewPkg { ko_navigate?.ko_switchToWebView(bindMap: nil) }
            return
        }
        let stateKey = ko_appState.ko_inWeb ? "web" : "native"
        let dispatchTable: [String: () -> Void] = [
            "native": { if !isReviewPkg { self.ko_navigate?.ko_switchToWebView(bindMap: map) } },
            "web": { self.ko_bindNotify?.ko_postBindInviteCodeNotification(userInfo: map) }
        ]
        dispatchTable[stateKey]?()
    }

    func ko_completeBind(success: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        let msg = success ? "" : (errorMsg.isEmpty ? "Bind Failed".ko_localized : errorMsg)
        completion(msg)
    }
}
