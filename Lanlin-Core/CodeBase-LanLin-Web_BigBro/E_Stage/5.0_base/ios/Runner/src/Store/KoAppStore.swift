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
        if index >= ko_middlewares.count {
            return { [weak self] finalAction in
                self?.ko_applyReducers(finalAction)
            }
        }
        let middleware = ko_middlewares[index]
        return { [weak self] currentAction in
            guard let self = self else { return }
            let next = self.ko_buildMiddlewareChain(index: index + 1, action: currentAction)
            middleware.ko_handle(action: currentAction, store: self, next: next)
        }
    }

    private func ko_applyReducers(_ action: KoAction) {
        var newState = ko_state
        for reducer in ko_reducers {
            newState = reducer.ko_reduce(state: newState, action: action)
        }
        ko_state = newState
        ko_notifySubscribers()
    }

    private func ko_notifySubscribers() {
        for case let subscriber as KoStoreSubscriber in ko_subscribers.allObjects {
            subscriber.ko_stateDidChange(ko_state)
        }
    }
}
