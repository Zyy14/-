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
        ko_buildMiddlewareChain(index: 0, action: action)(action)
    }

    private func ko_buildMiddlewareChain(index: Int, action: KoAction) -> (KoAction) -> Void {
        return { [weak self] dispatchedAction in
            self?.ko_executeChainStep(dispatchedAction, at: index)
        }
    }

    /// Lazily drives middleware chain forward one position at a time
    private func ko_executeChainStep(_ action: KoAction, at position: Int) {
        guard position < ko_middlewares.count else {
            ko_applyReducers(action)
            return
        }
        let target = ko_middlewares[position]
        let forward: (KoAction) -> Void = { [weak self] passed in
            self?.ko_executeChainStep(passed, at: position + 1)
        }
        target.ko_handle(action: action, store: self, next: forward)
    }

    private func ko_applyReducers(_ action: KoAction) {
        var snapshots: [KoAppState] = [ko_state]
        ko_reducers.enumerated().forEach { offset, reducer in
            let previous = snapshots[offset]
            snapshots.append(reducer.ko_reduce(state: previous, action: action))
        }
        ko_state = snapshots[snapshots.count - 1]
        ko_notifySubscribers()
    }

    private func ko_notifySubscribers() {
        ko_subscribers.allObjects
            .compactMap { $0 as? KoStoreSubscriber }
            .forEach { $0.ko_stateDidChange(ko_state) }
    }
}
