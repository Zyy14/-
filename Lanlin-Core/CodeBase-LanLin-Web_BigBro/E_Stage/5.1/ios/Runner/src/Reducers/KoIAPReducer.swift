import Foundation

struct KoIAPReducer: KoReducerProtocol {

    /// 构建闭包匹配链，将 IAP Action 映射为目标状态
    private func ko_buildMatchers() -> [(KoIAPAction) -> KoIAPStatus?] {
        var chain: [(KoIAPAction) -> KoIAPStatus?] = []
        chain.append { guard case .createOrder = $0 else { return nil }; return .creating }
        chain.append { guard case .startPayment = $0 else { return nil }; return .purchasing }
        chain.append { guard case .verifyReceipt = $0 else { return nil }; return .verifying }
        chain.append { guard case .complete = $0 else { return nil }; return .idle }
        chain.append { guard case .failed = $0 else { return nil }; return .failed }
        chain.append { guard case .cancelled = $0 else { return nil }; return .idle }
        return chain
    }

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .iap(let iapAction) = action else {
            return state
        }
        guard let nextStatus = ko_buildMatchers().lazy.compactMap({ $0(iapAction) }).first else {
            return state
        }
        var result = state
        result.ko_iapState.ko_status = nextStatus
        return result
    }
}
