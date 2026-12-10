import Foundation

struct KoConfigReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .config(let configAction) = action else {
            return state
        }

        var verb = ""
        var carriedKey = ""

        switch configAction {
        case .configLoaded(_, _, let encKey):
            verb = "loaded"
            carriedKey = encKey
        case .strategyLoaded:
            verb = "strategy"
        case .configFailed:
            verb = "failed"
        default:
            break
        }

        let desk: [String: (inout KoConfigState) -> Void] = [
            "loaded": { slot in
                slot.ko_configLoaded = true
                slot.ko_encKey = carriedKey
            },
            "strategy": { slot in
                slot.ko_strategyLoaded = true
            },
            "failed": { slot in
                slot.ko_configLoaded = false
            }
        ]

        var newState = state
        if let handler = desk[verb] {
            handler(&newState.ko_configState)
        }
        return newState
    }
}
