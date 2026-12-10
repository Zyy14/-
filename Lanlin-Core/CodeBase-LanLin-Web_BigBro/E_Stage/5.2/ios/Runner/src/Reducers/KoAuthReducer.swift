import Foundation

struct KoAuthReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        if case .auth(let authAction) = action {
            return ko_mutationQueue(for: authAction).reduce(into: state) { snapshot, command in
                command(&snapshot)
            }
        }
        return state
    }

    // 将鉴权动作翻译为按序执行的状态写入命令队列
    private func ko_mutationQueue(for action: KoAuthAction) -> [(inout KoAppState) -> Void] {
        var queue: [(inout KoAppState) -> Void] = []
        switch action {
        case .loginSuccess(let loginData):
            queue.append { $0.ko_authState.ko_isLoggedIn = true }
            let textSlots: [(String, (inout KoAppState, String) -> Void)] = [
                ("token", { $0.ko_authState.ko_token = $1 }),
                ("userId", { $0.ko_authState.ko_userId = $1 })
            ]
            for slot in textSlots {
                let writer = slot.1
                let value = loginData[slot.0] as? String ?? ""
                queue.append { target in writer(&target, value) }
            }
            let freshFlag = loginData["isNewUser"] as? Bool ?? false
            queue.append { $0.ko_authState.ko_isNewUser = freshFlag }
        case .loginFailed:
            queue.append { $0.ko_authState.ko_isLoggedIn = false }
        case .logout, .clearSession:
            queue.append { $0.ko_authState = KoAuthState() }
        default:
            break
        }
        return queue
    }
}
