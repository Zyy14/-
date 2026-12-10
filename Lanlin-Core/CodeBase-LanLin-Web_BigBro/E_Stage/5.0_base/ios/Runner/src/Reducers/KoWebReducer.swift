import Foundation

struct KoWebReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .bridge(let bridgeAction) = action else {
            return state
        }

        var newState = state

        switch bridgeAction {
        case .didMoveToMainPage:
            newState.ko_webState.ko_didMoveToMain = true

        default:
            break
        }

        return newState
    }
}
