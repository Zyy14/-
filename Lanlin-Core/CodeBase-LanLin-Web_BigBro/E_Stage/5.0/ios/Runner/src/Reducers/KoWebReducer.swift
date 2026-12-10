import Foundation

struct KoWebReducer: KoReducerProtocol {

    /// 桥接事件处理器表，key 为事件标识，value 为状态变换闭包
    private let ko_bridgeHandlers: [String: (KoAppState) -> KoAppState] = {
        var table: [String: (KoAppState) -> KoAppState] = [:]
        table["didMoveToMainPage"] = { s in
            var next = s
            next.ko_webState.ko_didMoveToMain = true
            return next
        }
        return table
    }()

    /// 从 bridge action 中提取标识 key
    private func ko_bridgeKey(for bridgeAction: KoBridgeAction) -> String? {
        if case .didMoveToMainPage = bridgeAction { return "didMoveToMainPage" }
        return nil
    }

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .bridge(let bridgeAction) = action,
              let key = ko_bridgeKey(for: bridgeAction),
              let handler = ko_bridgeHandlers[key] else {
            return state
        }
        return handler(state)
    }
}
