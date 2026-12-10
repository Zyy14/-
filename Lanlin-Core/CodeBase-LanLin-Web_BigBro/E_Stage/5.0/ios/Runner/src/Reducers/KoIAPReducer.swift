import Foundation

struct KoIAPReducer: KoReducerProtocol {

    /// 将 iapAction 映射为目标状态，无匹配则返回 nil
    private func ko_resolveStatus(from iapAction: KoIAPAction) -> String? {
        if case .createOrder = iapAction { return "creating" }
        if case .startPayment = iapAction { return "purchasing" }
        if case .verifyReceipt = iapAction { return "verifying" }
        if case .complete = iapAction { return "idle" }
        if case .failed = iapAction { return "failed" }
        if case .cancelled = iapAction { return "idle" }
        return nil
    }

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .iap(let iapAction) = action else {
            return state
        }

        guard let nextStatus = ko_resolveStatus(from: iapAction) else {
            return state
        }

        var newState = state
        newState.ko_iapState.ko_status = nextStatus
        return newState
    }
}
