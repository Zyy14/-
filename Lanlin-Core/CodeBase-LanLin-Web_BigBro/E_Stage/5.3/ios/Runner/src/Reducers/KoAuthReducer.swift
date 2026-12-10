import Foundation

struct KoAuthReducer: KoReducerProtocol {

    /// 绑定登录凭证到认证状态
    private func ko_bindCredentials(_ raw: [String: Any], target: inout KoAuthState) {
        let keys = ["token", "userId", "isNewUser"]
        let vals = keys.map { raw[$0] }
        target.ko_isLoggedIn = true
        target.ko_token = vals[0] as? String ?? ""
        target.ko_userId = vals[1] as? String ?? ""
        target.ko_isNewUser = vals[2] as? Bool ?? false
    }

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .auth(let authAction) = action else {
            return state
        }

        var newState = state

        let isSessionReset: Bool = {
            if case .logout = authAction { return true }
            if case .clearSession = authAction { return true }
            return false
        }()

        if isSessionReset {
            newState.ko_authState = KoAuthState()
            return newState
        }

        if case .loginFailed = authAction {
            newState.ko_authState.ko_isLoggedIn = false
            return newState
        }

        if case .loginSuccess(let loginData) = authAction {
            ko_bindCredentials(loginData, target: &newState.ko_authState)
        }

        return newState
    }
}
