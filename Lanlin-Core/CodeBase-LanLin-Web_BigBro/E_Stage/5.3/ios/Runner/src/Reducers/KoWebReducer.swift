import Foundation

struct KoWebReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        var output = state
        ko_applyBridgeTransition(&output, action: action)
        return output
    }
}

extension KoWebReducer {
    /// bridge action 突变适配层
    private func ko_applyBridgeTransition(_ state: inout KoAppState, action: KoAction) {
        guard case .bridge(let evt) = action else { return }
        guard case .didMoveToMainPage = evt else { return }
        state.ko_webState.ko_didMoveToMain = true
    }
}
