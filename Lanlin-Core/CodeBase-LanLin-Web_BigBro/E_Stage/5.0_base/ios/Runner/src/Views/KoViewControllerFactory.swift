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
        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
            vc.ko_scriptInjector = KoScriptInjector(networkMiddleware: appDelegate.ko_networkMiddleware)
        }
        let chain = KoBridgeChain()
        chain.ko_addNode(KoNavigationBridgeNode())
        chain.ko_addNode(KoWebControlBridgeNode())
        chain.ko_addNode(KoPurchaseBridgeNode())
        chain.ko_addNode(KoConfigBridgeNode())
        chain.ko_addNode(KoNativeActionBridgeNode())
        vc.ko_bridgeChain = chain
        return vc
    }

    func ko_makeSimpleWebViewController(url: URL?, showNavBar: Bool) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        vc.ko_url = url
        vc.ko_prefersNavigationBarHidden = !showNavBar
        return vc
    }

    func ko_methonSwitchToWebView(bindMap: [String: Any]?) {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        let vc = self.ko_makeWebViewController()
        if let map = bindMap {
            vc.ko_bindMap = map
        }
        appDelegate.window?.rootViewController = KoNavigationController(rootViewController: vc)
        appDelegate.window?.makeKeyAndVisible()
    }
}
