import Foundation

struct KoConfigReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .config(let configAction) = action else {
            return state
        }

        var newState = state

        let resolvers: [(KoConfigAction, KoConfigState) -> KoConfigState?] = [
            { act, cfg in
                guard case .configLoaded(_, _, let encKey) = act else { return nil }
                var next = cfg
                next.ko_configLoaded = true
                next.ko_encKey = encKey
                return next
            },
            { act, cfg in
                guard case .strategyLoaded = act else { return nil }
                var next = cfg
                next.ko_strategyLoaded = true
                return next
            },
            { act, cfg in
                guard case .configFailed = act else { return nil }
                var next = cfg
                next.ko_configLoaded = false
                return next
            }
        ]

        for resolve in resolvers {
            if let resolved = resolve(configAction, newState.ko_configState) {
                newState.ko_configState = resolved
                break
            }
        }

        return newState
    }
}
