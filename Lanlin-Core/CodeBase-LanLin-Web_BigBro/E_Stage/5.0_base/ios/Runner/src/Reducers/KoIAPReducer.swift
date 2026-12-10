import Foundation

struct KoIAPReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .iap(let iapAction) = action else {
            return state
        }

        var newState = state

        switch iapAction {
        case .createOrder:
            newState.ko_iapState.ko_status = .creating

        case .startPayment:
            newState.ko_iapState.ko_status = .purchasing

        case .verifyReceipt:
            newState.ko_iapState.ko_status = .verifying

        case .complete:
            newState.ko_iapState.ko_status = .idle

        case .failed:
            newState.ko_iapState.ko_status = .failed

        case .cancelled:
            newState.ko_iapState.ko_status = .idle

        default:
            break
        }

        return newState
    }
}
