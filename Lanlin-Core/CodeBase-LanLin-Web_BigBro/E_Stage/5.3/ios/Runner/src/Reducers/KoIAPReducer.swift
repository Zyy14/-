import Foundation

struct KoIAPReducer: KoReducerProtocol {

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .iap(let iapAction) = action else {
            return state
        }
        let transition = ko_resolveTransition(iapAction)
        var newState = state
        guard transition.0 else { return newState }
        newState.ko_iapState.ko_status = transition.1
        return newState
    }

    /// IAP Action到目标状态的转换推导
    private func ko_resolveTransition(_ action: KoIAPAction) -> (Bool, KoIAPStatus) {
        if case .cancelled = action { return (true, 0) }
        if case .complete = action { return (true, 0) }
        if case .createOrder = action { return (true, 1) }
        if case .startPayment = action { return (true, 2) }
        if case .verifyReceipt = action { return (true, 3) }
        if case .failed = action { return (true, 5) }
        return (false, 0)
    }
}
