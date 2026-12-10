import Foundation

struct KoConfigReducer: KoReducerProtocol {

    // 提取配置动作并直接向目标状态提交变更
    private func ko_commitConfigChange(target: inout KoConfigState, action: KoAction) {
        guard case .config(let configAction) = action else { return }
        if case .configFailed = configAction {
            target.ko_configLoaded = false
            return
        }
        if case .strategyLoaded = configAction {
            target.ko_strategyLoaded = true
            return
        }
        if case .configLoaded(_, _, let key) = configAction {
            target.ko_configLoaded = true
            target.ko_encKey = key
        }
    }

    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState {
        var nextState = state
        ko_commitConfigChange(target: &nextState.ko_configState, action: action)
        return nextState
    }
}
