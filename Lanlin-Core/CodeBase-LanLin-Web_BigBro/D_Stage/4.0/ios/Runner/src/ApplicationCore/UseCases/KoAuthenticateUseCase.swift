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
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_config.ko_getConfig { [weak self] success in
            guard let self else { return }

            guard success else {
                completion(["result": false, "msg": ""])
                return
            }

            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let code = parameters["code"] ?? ""
        if code == ko_appState.ko_defaultInviteCode {
            completion("Bind Failed".ko_translate())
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

    func ko_optionalRiskEncryptedInfo() -> String? {
        guard let map = ko_appState.ko_config?["riskControlInfoConfig"] as? [String: Any],
              let encryptKey = map["k_factor"] as? String else {
            return nil
        }
        let info = ko_crypto.ko_aes128Encrypt(data: ko_crypto.ko_buildRiskParameters(), key: encryptKey)
        return info.isEmpty ? nil : info
    }

    func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1

        let user = KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
        ko_session.ko_saveUser(user: user)

        ko_push.ko_connectRemotePush()

        ko_config.ko_getStrategy(completion: completion)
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

    func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        ko_config.ko_getStrategy { [weak self] _ in
            guard let self else { return }

            let map = self.ko_bindResultUserInfoMap(success: success)
            self.ko_applyBindNavigationOrNotify(fromA: fromA, map: map)
            self.ko_completeBind(success: success, errorMsg: errorMsg, completion: completion)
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
    }

    func ko_completeBind(success: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        if success {
            completion("")
        } else if errorMsg.isEmpty {
            completion("Bind Failed".ko_translate())
        } else {
            completion(errorMsg)
        }
    }
}
