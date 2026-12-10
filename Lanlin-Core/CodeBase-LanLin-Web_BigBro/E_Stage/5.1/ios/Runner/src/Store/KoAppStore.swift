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
        let chain = ko_buildMiddlewareChain(index: 0, action: action)
        chain(action)
    }

    private func ko_buildMiddlewareChain(index: Int, action: KoAction) -> (KoAction) -> Void {
        let applicable = Array(ko_middlewares.suffix(from: min(index, ko_middlewares.count)))
        return ko_composeHandlers(applicable)
    }

    /// 逆序合成中间件处理链
    private func ko_composeHandlers(_ middlewares: [KoMiddlewareProtocol]) -> (KoAction) -> Void {
        var handler: (KoAction) -> Void = { [weak self] act in
            self?.ko_applyReducers(act)
        }
        for mw in middlewares.reversed() {
            let downstream = handler
            handler = { [weak self] act in
                guard let self = self else { return }
                mw.ko_handle(action: act, store: self, next: downstream)
            }
        }
        return handler
    }

    private func ko_applyReducers(_ action: KoAction) {
        var snapshot = ko_state
        var iterator = ko_reducers.makeIterator()
        while let handler = iterator.next() {
            snapshot = handler.ko_reduce(state: snapshot, action: action)
        }
        ko_state = snapshot
        ko_notifySubscribers()
    }

    private func ko_notifySubscribers() {
        let listeners = ko_subscribers.allObjects.compactMap { $0 as? KoStoreSubscriber }
        listeners.forEach { $0.ko_stateDidChange(ko_state) }
    }
}
