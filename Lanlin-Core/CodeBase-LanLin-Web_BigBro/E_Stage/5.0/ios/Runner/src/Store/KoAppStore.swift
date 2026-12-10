import Foundation

protocol KoStoreSubscriber: AnyObject {
    func ko_stateDidChange(_ state: KoAppState)
}

protocol KoMiddlewareProtocol {
    func ko_handle(action: KoAction, store: KoAppStore, next: @escaping (KoAction) -> Void)
}

protocol KoReducerProtocol {
    func ko_reduce(state: KoAppState, action: KoAction) -> KoAppState
}

public class KoAppStore {

    private(set) var ko_state = KoAppState()
    private var ko_subscribers = NSHashTable<AnyObject>.weakObjects()
    private var ko_middlewares: [KoMiddlewareProtocol] = []
    private var ko_reducers: [KoReducerProtocol] = []

    func ko_addMiddleware(_ middleware: KoMiddlewareProtocol) {
        ko_middlewares.append(middleware)
    }

    func ko_addReducer(_ reducer: KoReducerProtocol) {
        ko_reducers.append(reducer)
    }

    func ko_subscribe(_ subscriber: KoStoreSubscriber) {
        ko_subscribers.add(subscriber)
    }

    func ko_unsubscribe(_ subscriber: KoStoreSubscriber) {
        ko_subscribers.remove(subscriber)
    }

    func ko_dispatch(_ action: KoAction) {
        var pendingAction = action
        let pipeline: [(KoAction) -> KoAction] = [{ $0 }]
        pendingAction = pipeline.reduce(pendingAction) { $1($0) }
        ko_runMiddlewarePipeline(action: pendingAction)
    }

    /// 迭代方式构建并执行中间件管道
    private func ko_runMiddlewarePipeline(action: KoAction) {
        guard !ko_middlewares.isEmpty else {
            ko_applyReducers(action)
            return
        }
        var steps = ko_middlewares
        var execute: ((KoAction) -> Void)!
        execute = { [weak self] currentAction in
            guard let self = self else { return }
            if steps.isEmpty {
                self.ko_applyReducers(currentAction)
            } else {
                let current = steps.removeFirst()
                current.ko_handle(action: currentAction, store: self, next: execute)
            }
        }
        execute(action)
    }

    private func ko_applyReducers(_ action: KoAction) {
        ko_state = ko_reducers.reduce(ko_state) { $1.ko_reduce(state: $0, action: action) }
        ko_notifySubscribers()
    }

    /// 过滤出有效的订阅者列表
    private func ko_validSubscribers() -> [KoStoreSubscriber] {
        return ko_subscribers.allObjects.compactMap { $0 as? KoStoreSubscriber }
    }

    private func ko_notifySubscribers() {
        let snapshot = ko_state
        ko_validSubscribers().forEach { $0.ko_stateDidChange(snapshot) }
    }
}
