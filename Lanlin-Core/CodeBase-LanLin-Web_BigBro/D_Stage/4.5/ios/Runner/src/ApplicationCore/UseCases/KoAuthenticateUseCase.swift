//
//  KoAuthenticateUseCase.swift
//  Runner
//
//  认证用例：原 KoAuthService 编排逻辑迁入此处，仅依赖端口。
//

import Foundation

// MARK: - Login Request Builder

private class KoLoginRequestBuilder {
    private var url: String = ""
    private var params: [String: Any] = [:]

    func ko_setUrl(_ u: String) -> KoLoginRequestBuilder {
        url = u
        return self
    }

    func ko_addParam(key: String, value: Any) -> KoLoginRequestBuilder {
        params[key] = value
        return self
    }

    func ko_build() -> (url: String, parameters: [String: Any]) {
        return (url, params)
    }
}

// MARK: - Post-Login Action Queue

private struct KoPostLoginActions {
    let items: [() -> Void]

    func ko_execute() {
        items.forEach { $0() }
    }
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
        let isLogged = ko_session.ko_isLoggedIn()
        let fallback: () -> Void = { completion(["result": false, "msg": ""]) }

        guard isLogged else { fallback(); return }

        ko_config.ko_getConfig { [weak self] configOk in
            guard let self else { return }
            let actions: [Bool: () -> Void] = [
                true: { [weak self] in
                    guard let self else { return }
                    self.ko_push.ko_connectRemotePush()
                    self.ko_config.ko_getStrategy(completion: completion)
                },
                false: fallback
            ]
            actions[configOk]?()
        }
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_config.ko_getConfig { [weak self] configOk in
            guard let self else { return }
            guard configOk else {
                completion(["result": false, "msg": ""])
                return
            }
            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let code = parameters["code"] ?? ""
        guard code != ko_appState.ko_defaultInviteCode else {
            completion("Bind Failed".ko_localized)
            return
        }

        let fromA = parameters["source"] == "2"
        ko_applyPreBindHud(fromA: fromA)

        let requestParams = ko_bindRequestParameters(parameters: parameters, invitationCode: code)
        ko_http.ko_post(url: ko_appState.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self else { return }
            let success = self.ko_parseBindSuccess(from: response)
            self.ko_handleBindResult(success: success, fromA: fromA, errorMsg: response.ko_msg, completion: completion)
        }
    }
}

private extension KoAuthenticateUseCase {

    func ko_applyPreBindHud(fromA: Bool) {
        if fromA { ko_hud?.ko_showHud() }
    }

    func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let spec = ko_loginRequestSpec(inviteCode: inviteCode)

        ko_http.ko_post(url: spec.url, parameters: spec.parameters) { [weak self] response in
            guard let self else { return }

            let loginData = response.ko_isSuccess() ? response.ko_data as? [String: Any] : nil
            switch loginData {
            case .some(let data):
                self.ko_handleLoginSuccess(loginData: data, completion: completion)
            case .none:
                completion(["result": false, "msg": response.ko_msg])
            }
        }
    }

    func ko_loginRequestSpec(inviteCode: String?) -> (url: String, parameters: [String: Any]) {
        if let code = inviteCode, !code.isEmpty {
            let isCRValue = code == ko_appState.ko_defaultInviteCode ? "true" : "false"
            let spec = KoLoginRequestBuilder()
                .ko_setUrl(ko_appState.ko_inviteCodeLogin)
                .ko_addParam(key: "code", value: code)
                .ko_addParam(key: "type", value: "2")
                .ko_addParam(key: "isCR", value: isCRValue)
                .ko_build()
            return spec
        }

        var builder = KoLoginRequestBuilder()
            .ko_setUrl(ko_appState.ko_oauth)
            .ko_addParam(key: "token", value: ko_appState.ko_uuid)
            .ko_addParam(key: "oauthType", value: "6")
            .ko_addParam(key: "isCR", value: "true")

        if let info = ko_optionalRiskEncryptedInfo() {
            builder = builder.ko_addParam(key: "info", value: info)
        }

        return builder.ko_build()
    }

    func ko_optionalRiskEncryptedInfo() -> String? {
        let encryptKey = (ko_appState.ko_config?["riskControlInfoConfig"] as? [String: Any])?["k_factor"] as? String
        return encryptKey.flatMap { key -> String? in
            let info = ko_crypto.ko_aes128Encrypt(data: ko_crypto.ko_buildRiskParameters(), key: key)
            return info.isEmpty ? nil : info
        }
    }

    func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let userInfo = loginData["userInfo"] as? [String: Any]
        let user = KoUser(
            userId: (userInfo?["userId"] as? String) ?? "",
            token: (loginData["token"] as? String) ?? "",
            userInfo: userInfo,
            isNewUser: ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        )

        let actions = KoPostLoginActions(items: [
            { [weak self] in self?.ko_session.ko_saveUser(user: user) },
            { [weak self] in self?.ko_push.ko_connectRemotePush() }
        ])
        actions.ko_execute()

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
        guard response.ko_isSuccess() else { return false }
        return (response.ko_data as? [String: Any]).flatMap { $0["isSuccess"] as? Bool } ?? false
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
        let failurePatch: [String: Any] = success ? [:] : ["failure": "1"]
        return base.merging(failurePatch) { _, new in new }
    }

    func ko_applyBindNavigationOrNotify(fromA: Bool, map: [String: Any]) {
        let isReviewPkg = ko_appState.ko_strategy?["isReviewPkg"] as? Bool ?? true

        if fromA {
            ko_hud?.ko_dismissHud()
            if !isReviewPkg { ko_navigate?.ko_switchToWebView(bindMap: nil) }
            return
        }

        let routeTable: [Bool: () -> Void] = [
            true: { [weak self] in
                guard let self, !isReviewPkg else { return }
                self.ko_navigate?.ko_switchToWebView(bindMap: map)
            },
            false: { [weak self] in
                self?.ko_bindNotify?.ko_postBindInviteCodeNotification(userInfo: map)
            }
        ]
        routeTable[!ko_appState.ko_inWeb]?()
    }

    func ko_completeBind(success: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        let resultMsg: String
        switch (success, errorMsg.isEmpty) {
        case (true, _):
            resultMsg = ""
        case (false, true):
            resultMsg = "Bind Failed".ko_localized
        case (false, false):
            resultMsg = errorMsg
        }
        completion(resultMsg)
    }
}
