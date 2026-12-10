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

    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let failResult: [String: Any] = ["result": false, "msg": ""]
        guard ko_session.ko_isLoggedIn() else { completion(failResult); return }

        ko_config.ko_getConfig { [weak self] success in
            guard let self else { return }
            let dispatcher: [Bool: () -> Void] = [
                true: { [weak self] in
                    guard let self else { return }
                    self.ko_push.ko_connectRemotePush()
                    self.ko_config.ko_getStrategy(completion: completion)
                },
                false: { completion(failResult) }
            ]
            dispatcher[success]?()
        }
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let loginExecutor: (Bool) -> Void = { [weak self] success in
            guard let self else { return }
            guard success else { completion(["result": false, "msg": ""]); return }
            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
        ko_config.ko_getConfig(completion: loginExecutor)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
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
    }
}

private extension KoAuthenticateUseCase {

    func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let spec = ko_loginRequestSpec(inviteCode: inviteCode)

        ko_http.ko_post(url: spec.url, parameters: spec.parameters) { [weak self] response in
            guard let self else { return }

            guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": response.ko_msg])
                return
            }

            self.ko_handleLoginSuccess(loginData: loginData, completion: completion)
        }
    }

    func ko_loginRequestSpec(inviteCode: String?) -> (url: String, parameters: [String: Any]) {
        if let code = inviteCode, !code.isEmpty {
            let isCRValue = code == ko_appState.ko_defaultInviteCode ? "true" : "false"
            let params: [String: Any] = ["code": code, "type": "2", "isCR": isCRValue]
            return (ko_appState.ko_inviteCodeLogin, params)
        }

        var params: [String: Any] = ["token": ko_appState.ko_uuid, "oauthType": "6", "isCR": "true"]
        ko_optionalRiskEncryptedInfo().map { params["info"] = $0 }
        return (ko_appState.ko_oauth, params)
    }

    func ko_optionalRiskEncryptedInfo() -> String? {
        let encryptKey = (ko_appState.ko_config?["riskControlInfoConfig"] as? [String: Any])
            .flatMap { $0["k_factor"] as? String }
        return encryptKey.flatMap { key -> String? in
            let info = ko_crypto.ko_aes128Encrypt(data: ko_crypto.ko_buildRiskParameters(), key: key)
            return info.isEmpty ? nil : info
        }
    }

    func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_buildAndPersistUser(from: loginData)
        ko_push.ko_connectRemotePush()
        ko_config.ko_getStrategy(completion: completion)
    }

    /// 从登录数据中构建并持久化用户
    func ko_buildAndPersistUser(from loginData: [String: Any]) {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        ko_session.ko_saveUser(user: KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister))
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
        let result = response.ko_isSuccess()
            ? (response.ko_data as? [String: Any]).flatMap { $0["isSuccess"] as? Bool }
            : nil
        return result ?? false
    }

    func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        ko_config.ko_getStrategy { [weak self] _ in
            guard let self else { return }
            let map = self.ko_bindResultUserInfoMap(success: success)
            let afterStrategy: [() -> Void] = [
                { [weak self] in self?.ko_applyBindNavigationOrNotify(fromA: fromA, map: map) },
                { [weak self] in self?.ko_completeBind(success: success, errorMsg: errorMsg, completion: completion) }
            ]
            afterStrategy.forEach { $0() }
        }
    }

    func ko_bindResultUserInfoMap(success: Bool) -> [String: Any] {
        var map: [String: Any] = [:]
        map["strategyData"] = ko_appState.ko_strategy ?? [:]
        if !success {
            map["failure"] = "1"
        }
        return map
    }

    func ko_applyBindNavigationOrNotify(fromA: Bool, map: [String: Any]) {
        let isReviewPkg = ko_appState.ko_strategy?["isReviewPkg"] as? Bool ?? true
        let routeKey = fromA ? "fromA" : (ko_appState.ko_inWeb ? "inWeb" : "notInWeb")
        let routeTable: [String: () -> Void] = [
            "fromA": { [weak self] in
                self?.ko_hud?.ko_dismissHud()
                if !isReviewPkg { self?.ko_navigate?.ko_switchToWebView(bindMap: nil) }
            },
            "notInWeb": { [weak self] in
                if !isReviewPkg { self?.ko_navigate?.ko_switchToWebView(bindMap: map) }
            },
            "inWeb": { [weak self] in
                self?.ko_bindNotify?.ko_postBindInviteCodeNotification(userInfo: map)
            }
        ]
        routeTable[routeKey]?()
    }

    func ko_completeBind(success: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        let msgResolver: [Bool: () -> String] = [
            true: { "" },
            false: { errorMsg.isEmpty ? "Bind Failed".ko_localized : errorMsg }
        ]
        completion(msgResolver[success]?() ?? "")
    }
}
