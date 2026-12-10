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
        let dependencies = ko_resolveWebDependencies()
        vc.ko_scriptInjector = dependencies.injector
        vc.ko_bridgeChain = dependencies.chain
        return vc
    }

    // 聚合 WebViewController 的桥接链与脚本注入器依赖
    private func ko_resolveWebDependencies() -> (injector: KoScriptInjector?, chain: KoBridgeChain) {
        var injector: KoScriptInjector? = nil
        if let app = UIApplication.shared.delegate as? AppDelegate {
            injector = KoScriptInjector(networkMiddleware: app.ko_networkMiddleware)
        }
        let chain = KoBridgeChain()
        chain.ko_addNode(KoNavigationBridgeNode())
        chain.ko_addNode(KoWebControlBridgeNode())
        chain.ko_addNode(KoPurchaseBridgeNode())
        chain.ko_addNode(KoConfigBridgeNode())
        chain.ko_addNode(KoNativeActionBridgeNode())
        return (injector: injector, chain: chain)
    }

    func ko_makeSimpleWebViewController(url: URL?, showNavBar: Bool) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        vc.ko_url = url
        vc.ko_prefersNavigationBarHidden = !showNavBar
        return vc
    }

    func ko_methonSwitchToWebView(bindMap: [String: Any]?) {
        let shared = UIApplication.shared
        if let app = shared.delegate as? AppDelegate {
            let vc = self.ko_makeWebViewController()
            if let map = bindMap {
                vc.ko_bindMap = map
            }
            if let target = app.window {
                let nav = KoNavigationController(rootViewController: vc)
                target.rootViewController = nav
                target.makeKeyAndVisible()
            }
        }
    }
}
