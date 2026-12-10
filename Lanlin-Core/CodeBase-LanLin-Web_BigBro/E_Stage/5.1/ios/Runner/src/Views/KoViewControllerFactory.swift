import UIKit

class KoViewControllerFactory {

    private let ko_store: KoAppStore

    init(store: KoAppStore) {
        self.ko_store = store
    }

    func ko_makeLoginViewController() -> KoLoginViewController {
        return KoLoginViewController(store: ko_store)
    }

    func ko_makeWebViewController() -> KoWebViewController {
        let nodeFactories: [() -> KoBridgeNodeProtocol] = [
            { KoNavigationBridgeNode() },
            { KoWebControlBridgeNode() },
            { KoPurchaseBridgeNode() },
            { KoConfigBridgeNode() },
            { KoNativeActionBridgeNode() }
        ]
        let chain = nodeFactories.reduce(into: KoBridgeChain()) { acc, factory in
            acc.ko_addNode(factory())
        }
        let vc = KoWebViewController(store: ko_store)
        vc.ko_bridgeChain = chain
        let middleware = (UIApplication.shared.delegate as? AppDelegate)?.ko_networkMiddleware
        vc.ko_scriptInjector = middleware.map { KoScriptInjector(networkMiddleware: $0) }
        return vc
    }

    func ko_makeSimpleWebViewController(url: URL?, showNavBar: Bool) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        vc.ko_url = url
        vc.ko_prefersNavigationBarHidden = !showNavBar
        return vc
    }

    func ko_methonSwitchToWebView(bindMap: [String: Any]?) {
        let delegate = UIApplication.shared.delegate
        guard let app = delegate as? AppDelegate else { return }
        let vc = self.ko_makeWebViewController()
        switch bindMap {
        case .some(let map):
            vc.ko_bindMap = map
        case .none:
            break
        }
        let nav = KoNavigationController(rootViewController: vc)
        app.window?.rootViewController = nav
        app.window?.makeKeyAndVisible()
    }
}
