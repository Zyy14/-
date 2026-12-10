//
//  KoAuthenticateUseCase.swift
//  Runner
//
//  认证用例：原 KoAuthService 编排逻辑迁入此处，仅依赖端口。
//

import Foundation

/// 登录请求封装
private struct KoLoginSpec {
    let url: String
    let parameters: [String: Any]
}

/// 绑定请求封装
private struct KoBindSpec {
    let url: String
    let parameters: [String: Any]
    let fromA: Bool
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
        
        let isLoggedIn = ko_session.ko_isLoggedIn()
        let failResult: [String: Any] = ["result": false, "msg": ""]

        guard isLoggedIn else {
            completion(failResult)
            return
        }

        ko_config.ko_getConfig { [weak self] configLoaded in
            guard let self else { return }
            let actions: [() -> Void] = configLoaded
                ? [{ self.ko_push.ko_connectRemotePush() }, { self.ko_config.ko_getStrategy(completion: completion) }]
                : [{ completion(failResult) }]
            actions.forEach { $0() }
        }
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        ko_config.ko_getConfig { [weak self] configLoaded in
            guard let self else { return }
            let proceed = configLoaded
            guard proceed else {
                completion(["result": false, "msg": ""])
                return
            }
            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        
        let spec = ko_buildBindSpec(from: parameters)
        guard let spec else {
            completion("Bind Failed".ko_localized)
            return
        }

        ko_activateHudIfNeeded(spec: spec)

        ko_http.ko_post(url: spec.url, parameters: spec.parameters) { [weak self] response in
            guard let self else { return }
            let success = self.ko_parseBindSuccess(from: response)
            self.ko_handleBindResult(success: success, fromA: spec.fromA, errorMsg: response.ko_msg, completion: completion)
        }
    }
}

private extension KoAuthenticateUseCase {

    func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        let spec = ko_buildLoginSpec(inviteCode: inviteCode)

        ko_http.ko_post(url: spec.url, parameters: spec.parameters) { [weak self] response in
            guard let self else { return }
            let loginData = response.ko_isSuccess() ? response.ko_data as? [String: Any] : nil
            guard let loginData else {
                completion(["result": false, "msg": response.ko_msg])
                return
            }
            self.ko_handleLoginSuccess(loginData: loginData, completion: completion)
        }
    }

    /// 将 inviteCode 构建为 KoLoginSpec 封装对象
    func ko_buildLoginSpec(inviteCode: String?) -> KoLoginSpec {
        
        if let code = inviteCode, !code.isEmpty {
            let isCR = code == ko_appState.ko_defaultInviteCode ? "true" : "false"
            let params: [String: Any] = ["code": code, "type": "2", "isCR": isCR]
            return KoLoginSpec(url: ko_appState.ko_inviteCodeLogin, parameters: params)
        }

        var oauthParams: [String: Any] = [
            "token": ko_appState.ko_uuid,
            "oauthType": "6",
            "isCR": "true"
        ]
        if let riskInfo = ko_optionalRiskEncryptedInfo() {
            oauthParams["info"] = riskInfo
        }
        return KoLoginSpec(url: ko_appState.ko_oauth, parameters: oauthParams)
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
        
        let user = ko_extractUser(from: loginData)
        let sideEffects: [() -> Void] = [
            { self.ko_session.ko_saveUser(user: user) },
            { self.ko_push.ko_connectRemotePush() }
        ]
        sideEffects.forEach { $0() }
        ko_config.ko_getStrategy(completion: completion)
    }

    /// 从登录响应数据中提取并构建 KoUser
    func ko_extractUser(from loginData: [String: Any]) -> KoUser {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
    }

    /// 将 parameters 构建为 KoBindSpec 封装对象，邀请码等于默认时返回 nil
    func ko_buildBindSpec(from parameters: [String: String]) -> KoBindSpec? {
        let code = parameters["code"] ?? ""
        guard code != ko_appState.ko_defaultInviteCode else { return nil }

        let fromA = parameters["source"] == "2"
        let requestParams: [String: Any] = [
            "invitationCode": code,
            "invitationType": "5",
            "fillType": parameters["fillType"] ?? "0",
            "source": parameters["source"] ?? "1"
        ]
        return KoBindSpec(url: ko_appState.ko_inviteCodeBind, parameters: requestParams, fromA: fromA)
    }

    func ko_activateHudIfNeeded(spec: KoBindSpec) {
        guard spec.fromA else { return }
        ko_hud?.ko_showHud()
    }

    func ko_parseBindSuccess(from response: KoNetworkResponse) -> Bool {
        if response.ko_isSuccess(), let data = response.ko_data as? [String: Any], let isSuccess = data["isSuccess"] as? Bool {
            return isSuccess
        }
        return false
    }

    func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        ko_config.ko_getStrategy { [weak self] _ in
            guard let self else { return }

            let map = self.ko_bindResultUserInfoMap(success: success)
            self.ko_applyBindNavigationOrNotify(fromA: fromA, map: map)
            self.ko_completeBind(success: success, errorMsg: errorMsg, completion: completion)
        }
    }

    func ko_bindResultUserInfoMap(success: Bool) -> [String: Any] {
        
        let base: [String: Any] = ["strategyData": ko_appState.ko_strategy ?? [:]]
        let extra: [String: Any] = success ? [:] : ["failure": "1"]
        return base.merging(extra) { _, new in new }
    }

    func ko_applyBindNavigationOrNotify(fromA: Bool, map: [String: Any]) {
        
        guard !fromA else {
            ko_applyFromABindNavigation()
            return
        }
        ko_applyWebOrNotifyNavigation(map: map)
    }

    func ko_applyFromABindNavigation() {
        ko_hud?.ko_dismissHud()
        let isReview = ko_appState.ko_strategy?["isReviewPkg"] as? Bool
        guard isReview == false else { return }
        ko_navigate?.ko_switchToWebView(bindMap: nil)
    }

    func ko_applyWebOrNotifyNavigation(map: [String: Any]) {
        guard !ko_appState.ko_inWeb else {
            ko_bindNotify?.ko_postBindInviteCodeNotification(userInfo: map)
            return
        }
        let isReview = ko_appState.ko_strategy?["isReviewPkg"] as? Bool
        guard isReview == false else { return }
        ko_navigate?.ko_switchToWebView(bindMap: map)
    }

    func ko_completeBind(success: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        if success {
            completion("")
        } else if errorMsg.isEmpty {
            completion("Bind Failed".ko_localized)
        } else {
            completion(errorMsg)
        }
    }
}
