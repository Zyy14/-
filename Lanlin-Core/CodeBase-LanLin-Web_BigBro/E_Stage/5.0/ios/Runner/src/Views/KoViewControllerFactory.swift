import UIKit

// MARK: - Bridge Chain Builder

private class KoBridgeChainBuilder {
    private var ko_chain = KoBridgeChain()

    func ko_addingNavigation() -> KoBridgeChainBuilder {
        ko_chain.ko_addNode(KoNavigationBridgeNode())
        return self
    }

    func ko_addingWebControl() -> KoBridgeChainBuilder {
        ko_chain.ko_addNode(KoWebControlBridgeNode())
        return self
    }

    func ko_addingPurchase() -> KoBridgeChainBuilder {
        ko_chain.ko_addNode(KoPurchaseBridgeNode())
        return self
    }

    func ko_addingConfig() -> KoBridgeChainBuilder {
        ko_chain.ko_addNode(KoConfigBridgeNode())
        return self
    }

    func ko_addingNativeAction() -> KoBridgeChainBuilder {
        ko_chain.ko_addNode(KoNativeActionBridgeNode())
        return self
    }

    func ko_build() -> KoBridgeChain {
        return ko_chain
    }
}

// MARK: - Factory

class KoViewControllerFactory {

    private let ko_store: KoAppStore

    init(store: KoAppStore) {
        self.ko_store = store
    }

    func ko_makeLoginViewController() -> KoLoginViewController {
        return KoLoginViewController(store: ko_store)
    }

    /// 使用 Builder 模式分阶段组装 Bridge 链路与脚本注入器
    func ko_makeWebViewController() -> KoWebViewController {
        let vc = KoWebViewController(store: ko_store)
        if let injector = ko_resolveScriptInjector() {
            vc.ko_scriptInjector = injector
        }
        vc.ko_bridgeChain = KoBridgeChainBuilder()
            .ko_addingNavigation()
            .ko_addingWebControl()
            .ko_addingPurchase()
            .ko_addingConfig()
            .ko_addingNativeAction()
            .ko_build()
        return vc
    }

    /// 通过配置闭包声明式设置简单 Web 页属性
    func ko_makeSimpleWebViewController(url: URL?, showNavBar: Bool) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        let configure: (KoSimpleWebViewController) -> Void = { target in
            target.ko_url = url
            target.ko_prefersNavigationBarHidden = !showNavBar
        }
        configure(vc)
        return vc
    }

    func ko_methonSwitchToWebView(bindMap: [String: Any]?) {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        let vc = self.ko_makeWebViewController()
        if let map = bindMap {
            vc.ko_bindMap = map
        }
        ko_installRootViewController(vc, into: appDelegate)
    }

    // MARK: - Private Helpers

    /// 从 AppDelegate 的网络中间件解析脚本注入器
    private func ko_resolveScriptInjector() -> KoScriptInjector? {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
        return KoScriptInjector(networkMiddleware: appDelegate.ko_networkMiddleware)
    }

    /// 将指定 VC 包裹在导航控制器中并设置为根控制器
    private func ko_installRootViewController(_ vc: UIViewController, into appDelegate: AppDelegate) {
        let nav = KoNavigationController(rootViewController: vc)
        appDelegate.window?.rootViewController = nav
        appDelegate.window?.makeKeyAndVisible()
    }
}
