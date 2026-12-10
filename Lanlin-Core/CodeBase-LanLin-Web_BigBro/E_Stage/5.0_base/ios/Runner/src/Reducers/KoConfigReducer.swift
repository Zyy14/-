import Foundation

struct KoConfigReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .config(let configAction) = action else {
            return state
        }

        var newState = state

        switch configAction {
        case .configLoaded(_, _, let encKey):
            newState.ko_configState.ko_configLoaded = true
            newState.ko_configState.ko_encKey = encKey

        case .strategyLoaded:
            newState.ko_configState.ko_strategyLoaded = true

        case .configFailed:
            newState.ko_configState.ko_configLoaded = false

        default:
            break
        }

        return newState
    }
}
