import Foundation

struct KoIAPReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .iap(let iapAction) = action else {
            return state
        }

        var resolved = state
        let command = ko_transitionCommands().lazy.compactMap { matcher in
            matcher(iapAction)
        }.first
        command?(&resolved)
        return resolved
    }
}

private extension KoIAPReducer {

    // Assembles matcher rows that translate purchase actions into state mutation commands
    func ko_transitionCommands() -> [(KoIAPAction) -> ((inout KoAppState) -> Void)?] {
        let mutate: (KoIAPStatus) -> (inout KoAppState) -> Void = { phase in
            { container in
                container.ko_iapState.ko_status = phase
            }
        }
        return [
            { probe in
                guard case .createOrder = probe else { return nil }
                return mutate(.creating)
            },
            { probe in
                guard case .startPayment = probe else { return nil }
                return mutate(.purchasing)
            },
            { probe in
                guard case .verifyReceipt = probe else { return nil }
                return mutate(.verifying)
            },
            { probe in
                guard case .complete = probe else { return nil }
                return mutate(.idle)
            },
            { probe in
                guard case .failed = probe else { return nil }
                return mutate(.failed)
            },
            { probe in
                guard case .cancelled = probe else { return nil }
                return mutate(.idle)
            }
        ]
    }
}
