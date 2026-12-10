import Foundation

struct KoAuthReducer: KoReducerProtocol {

    /// Auth action handler pipeline
    private var ko_handlerPipeline: [(KoAuthAction, inout KoAppState) -> Bool] {
        return [
            { action, state in
                guard case .loginSuccess(let data) = action else { return false }
                state.ko_authState.ko_isLoggedIn = true
                state.ko_authState.ko_token = data["token"] as? String ?? ""
                state.ko_authState.ko_userId = data["userId"] as? String ?? ""
                state.ko_authState.ko_isNewUser = data["isNewUser"] as? Bool ?? false
                return true
            },
            { action, state in
                guard case .loginFailed = action else { return false }
                state.ko_authState.ko_isLoggedIn = false
                return true
            },
            { action, state in
                if case .logout = action {
                    state.ko_authState = KoAuthState()
                    return true
                }
                if case .clearSession = action {
                    state.ko_authState = KoAuthState()
                    return true
                }
                return false
            }
        ]
    }

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .auth(let authAction) = action else {
            return state
        }
        var newState = state
        for handler in ko_handlerPipeline {
            if handler(authAction, &newState) {
                break
            }
        }
        return newState
    }
}
