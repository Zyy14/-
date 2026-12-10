import Foundation

struct KoAuthReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .auth(let authAction) = action else {
            return state
        }

        var newState = state

        switch authAction {
        case .loginSuccess(let loginData):
            newState.ko_authState.ko_isLoggedIn = true
            newState.ko_authState.ko_token = loginData["token"] as? String ?? ""
            newState.ko_authState.ko_userId = loginData["userId"] as? String ?? ""
            newState.ko_authState.ko_isNewUser = loginData["isNewUser"] as? Bool ?? false

        case .loginFailed:
            newState.ko_authState.ko_isLoggedIn = false

        case .logout, .clearSession:
            newState.ko_authState = KoAuthState()

        default:
            break
        }

        return newState
    }
}
