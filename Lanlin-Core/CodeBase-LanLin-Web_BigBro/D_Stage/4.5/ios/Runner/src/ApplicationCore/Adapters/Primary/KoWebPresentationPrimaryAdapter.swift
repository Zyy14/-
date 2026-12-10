//
//  KoWebPresentationPrimaryAdapter.swift
//  Runner
//
//  Web 主界面主适配器：壳可见性、会话、静默登录、语言、IAP 与分析。
//

import Foundation

// IAP 请求能力包：桥接 IAP 端口与调用参数
private struct KoIapRequestBridge {
    let parameters: [String: String]
    let completion: (_ status: String, _ payload: Any?) -> Void

    /// 通过能力包执行购买，将参数与回调一并转交端口
    func ko_dispatch(to port: KoWebIapCheckoutPort) {
        port.ko_executePurchase(parameters: parameters, completion: completion)
    }
}

public class KoWebPresentationPrimaryAdapter: KoWebPresentationDrivingPort {

    private let ko_surface: KoWebSurfaceStatePort
    private let ko_session: KoUserSessionPort
    private let ko_loginScene: KoLoginSceneDrivingPort
    private let ko_language: KoWebLanguageApplyingPort
    private let ko_createOrder: KoWebAnalyticsCreateOrderTrackingPort
    private let ko_iap: KoWebIapCheckoutPort

    /// 生命周期状态转换表：true = 进入 Web，false = 离开 Web
    private let ko_lifecycleTransitions: [Bool: (KoWebPresentationPrimaryAdapter) -> Void] = [
        true: { adapter in
            adapter.ko_surface.ko_inWeb = true
            adapter.ko_iap.ko_warmInAppPurchaseStack()
        },
        false: { adapter in
            adapter.ko_surface.ko_inWeb = false
        }
    ]

    public init(
        surface: KoWebSurfaceStatePort,
        session: KoUserSessionPort,
        loginScene: KoLoginSceneDrivingPort,
        language: KoWebLanguageApplyingPort,
        createOrder: KoWebAnalyticsCreateOrderTrackingPort,
        iap: KoWebIapCheckoutPort
    ) {
        self.ko_surface = surface
        self.ko_session = session
        self.ko_loginScene = loginScene
        self.ko_language = language
        self.ko_createOrder = createOrder
        self.ko_iap = iap
    }

    // MARK: - 生命周期（状态机驱动）

    public func ko_webShellViewDidLoad() {
        ko_applyLifecycleTransition(entering: true)
    }

    public func ko_webShellDeinitCleanup() {
        ko_applyLifecycleTransition(entering: false)
    }

    /// 通过状态转换表驱动生命周期副作用
    private func ko_applyLifecycleTransition(entering: Bool) {
        ko_lifecycleTransitions[entering]?(self)
    }

    // MARK: - 配置查询

    public func ko_startupSplashImageAssetName() -> String {
        return ko_surface.ko_bStartupBgName
    }

    public func ko_appStoreListingIdentifier() -> String {
        return ko_surface.ko_appId
    }

    // MARK: - 会话（桥接分发）

    public func ko_clearUserSessionForLogout() {
        ko_bridgeSessionClear(source: "logout")
    }

    public func ko_clearUserSessionForToC() {
        ko_bridgeSessionClear(source: "toc")
    }

    /// 桥接两种会话清除语义到统一端口调用
    private func ko_bridgeSessionClear(source: String) {
        let shouldClear = ["logout", "toc"].contains(source)
        guard shouldClear else { return }
        ko_session.ko_clearUserSession()
    }

    // MARK: - 静默登录

    public func ko_runSilenceReLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_routeLoginRequest(inviteCode: nil, completion: completion)
    }

    /// 中介者方法：路由登录请求至场景端口
    private func ko_routeLoginRequest(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_loginScene.ko_manualLogin(inviteCode: inviteCode, completion: completion)
    }

    // MARK: - 语言与分析（中介者解耦）

    public func ko_applyWebLanguageCode(_ code: String) {
        ko_mediateLanguageApplication(code: code)
    }

    /// 中介者方法：经由路由层将语言代码转发至语言端口
    private func ko_mediateLanguageApplication(code: String) {
        ko_language.ko_applyLanguageCode(code)
    }

    public func ko_trackCreateOrderAnalyticsEvent() {
        ko_mediateOrderTracking()
    }

    /// 中介者方法：经由路由层将埋点事件转发至分析端口
    private func ko_mediateOrderTracking() {
        ko_createOrder.ko_trackCreateOrderCreation()
    }

    // MARK: - IAP（能力包桥接）

    public func ko_configureIapOrderJsonSink(_ handler: @escaping (String) -> Void) {
        ko_iap.ko_configureOrderJsonLogSink(handler)
    }

    public func ko_startIapPurchase(parameters: [String: String], completion: @escaping (_ status: String, _ payload: Any?) -> Void) {
        let bridge = KoIapRequestBridge(parameters: parameters, completion: completion)
        bridge.ko_dispatch(to: ko_iap)
    }
}
