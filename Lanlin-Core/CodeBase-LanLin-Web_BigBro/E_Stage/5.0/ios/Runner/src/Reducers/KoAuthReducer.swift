import Foundation

struct KoAuthReducer: KoReducerProtocol {

    /// 从登录数据字典中构建认证状态
    func ko_buildAuthState(from data: [String: Any]) -> KoAuthState {
        var auth = KoAuthState()
        auth.ko_isLoggedIn = true
        auth.ko_token = data["token"] as? String ?? ""
        auth.ko_userId = data["userId"] as? String ?? ""
        auth.ko_isNewUser = data["isNewUser"] as? Bool ?? false
        return auth
    }

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .auth(let authAction) = action else {
            return state
        }

        var newState = state

        if case .loginSuccess(let loginData) = authAction {
            newState.ko_authState = ko_buildAuthState(from: loginData)
            return newState
        }

        if case .loginFailed = authAction {
            newState.ko_authState.ko_isLoggedIn = false
            return newState
        }

        let isLogout: Bool
        if case .logout = authAction {
            isLogout = true
        } else if case .clearSession = authAction {
            isLogout = true
        } else {
            isLogout = false
        }

        if isLogout {
            newState.ko_authState = KoAuthState()
        }

        return newState
    }
}
