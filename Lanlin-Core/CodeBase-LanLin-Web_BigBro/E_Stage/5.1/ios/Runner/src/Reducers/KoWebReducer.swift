import Foundation

struct KoWebReducer: KoReducerProtocol {

    /// 主页跳转状态变换
    private func ko_mainPageTransition(for state: KoAppState) -> KoAppState {
        var modified = state
        modified.ko_webState.ko_didMoveToMain = true
        return modified
    }

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        if case .bridge(let bridgeAction) = action,
           case .didMoveToMainPage = bridgeAction {
            return ko_mainPageTransition(for: state)
        }
        return state
    }
}
