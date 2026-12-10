import Foundation

struct KoWebReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        var webSlice = state.ko_webState
        webSlice.ko_didMoveToMain = true

        var landedState = state
        landedState.ko_webState = webSlice

        if case .bridge(.didMoveToMainPage) = action {
            return landedState
        }
        return state
    }
}
