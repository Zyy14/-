import Foundation

/// 描述一次配置状态变更的意图
struct KoConfigPatch {
    var ko_configLoaded: Bool?
    var ko_strategyLoaded: Bool?
    var ko_encKey: String?
}

struct KoConfigReducer: KoReducerProtocol {

    /// 从 configAction 中提取变更意图，无需处理则返回 nil
    func ko_patch(from configAction: KoConfigAction) -> KoConfigPatch? {
        if case .configLoaded(_, _, let encKey) = configAction {
            return KoConfigPatch(ko_configLoaded: true, ko_strategyLoaded: nil, ko_encKey: encKey)
        }
        if case .strategyLoaded = configAction {
            return KoConfigPatch(ko_configLoaded: nil, ko_strategyLoaded: true, ko_encKey: nil)
        }
        if case .configFailed = configAction {
            return KoConfigPatch(ko_configLoaded: false, ko_strategyLoaded: nil, ko_encKey: nil)
        }
        return nil
    }

    /// 将变更意图应用到 configState 上
    func ko_apply(patch: KoConfigPatch, to configState: KoConfigState) -> KoConfigState {
        var s = configState
        patch.ko_configLoaded.map { s.ko_configLoaded = $0 }
        patch.ko_strategyLoaded.map { s.ko_strategyLoaded = $0 }
        patch.ko_encKey.map { s.ko_encKey = $0 }
        return s
    }

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        guard case .config(let configAction) = action,
              let patch = ko_patch(from: configAction) else {
            return state
        }
        var newState = state
        newState.ko_configState = ko_apply(patch: patch, to: state.ko_configState)
        return newState
    }
}
