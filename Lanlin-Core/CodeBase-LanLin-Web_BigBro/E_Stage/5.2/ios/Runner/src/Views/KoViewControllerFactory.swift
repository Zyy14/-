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
        let vc = KoWebViewController(store: ko_store)
        let nodes: [KoBridgeNodeProtocol] = [
            KoNavigationBridgeNode(),
            KoWebControlBridgeNode(),
            KoPurchaseBridgeNode(),
            KoConfigBridgeNode(),
            KoNativeActionBridgeNode()
        ]
        let chain = nodes.reduce(into: KoBridgeChain()) { result, node in
            result.ko_addNode(node)
        }
        vc.ko_bridgeChain = chain
        if let mw = (UIApplication.shared.delegate as? AppDelegate)?.ko_networkMiddleware {
            vc.ko_scriptInjector = KoScriptInjector(networkMiddleware: mw)
        }
        return vc
    }

    func ko_makeSimpleWebViewController(url: URL?, showNavBar: Bool) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        vc.ko_url = url
        vc.ko_prefersNavigationBarHidden = !showNavBar
        return vc
    }

    func ko_methonSwitchToWebView(bindMap: [String: Any]?) {
        guard let delegate = UIApplication.shared.delegate else { return }
        guard let appDelegate = delegate as? AppDelegate else { return }
        let nav = KoNavigationController(rootViewController: ko_makeWebViewController())
        if let target = nav.viewControllers.first as? KoWebViewController, let map = bindMap {
            target.ko_bindMap = map
        }
        appDelegate.window?.rootViewController = nav
        appDelegate.window?.makeKeyAndVisible()
    }
}
