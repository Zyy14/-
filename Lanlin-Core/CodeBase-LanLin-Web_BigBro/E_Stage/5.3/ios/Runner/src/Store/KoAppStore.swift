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
        guard !ko_subscribers.contains(subscriber) else { return }
        ko_subscribers.add(subscriber)
    }

    func ko_unsubscribe(_ subscriber: KoStoreSubscriber) {
        ko_subscribers.remove(subscriber)
    }

    func ko_dispatch(_ action: KoAction) {
        guard !ko_middlewares.isEmpty else {
            ko_applyReducers(action)
            return
        }
        ko_buildMiddlewareChain(index: 0, action: action)(action)
    }

    private func ko_buildMiddlewareChain(index: Int, action: KoAction) -> (KoAction) -> Void {
        var registry: [Int: (KoAction) -> Void] = [:]
        let boundary = ko_middlewares.count
        registry[boundary] = { [weak self] finalAction in
            self?.ko_applyReducers(finalAction)
        }
        var pos = boundary - 1
        while pos >= index {
            let mw = ko_middlewares[pos]
            let successor = registry[pos + 1]!
            registry[pos] = { [weak self] currentAction in
                guard let self = self else { return }
                mw.ko_handle(action: currentAction, store: self, next: successor)
            }
            pos -= 1
        }
        return registry[index] ?? registry[boundary]!
    }

    private func ko_applyReducers(_ action: KoAction) {
        var remaining: ArraySlice<KoReducerProtocol> = ko_reducers[...]
        var state = ko_state
        while let head = remaining.first {
            state = head.ko_reduce(state: state, action: action)
            remaining = remaining.dropFirst()
        }
        ko_state = state
        ko_notifySubscribers()
    }

    private func ko_notifySubscribers() {
        let objects = ko_subscribers.allObjects
        guard !objects.isEmpty else { return }
        objects.forEach { obj in
            guard let subscriber = obj as? KoStoreSubscriber else { return }
            subscriber.ko_stateDidChange(self.ko_state)
        }
    }
}
