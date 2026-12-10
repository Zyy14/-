//
//  KoWebPresentationPrimaryAdapter.swift
//  Runner
//
//  Web 主界面主适配器：壳可见性、会话、静默登录、语言、IAP 与分析。
//

import Foundation

public class KoWebPresentationPrimaryAdapter: KoWebPresentationDrivingPort {

    private let ko_surface: KoWebSurfaceStatePort
    private let ko_session: KoUserSessionPort
    private let ko_loginScene: KoLoginSceneDrivingPort
    private let ko_language: KoWebLanguageApplyingPort
    private let ko_createOrder: KoWebAnalyticsCreateOrderTrackingPort
    private let ko_iap: KoWebIapCheckoutPort

    /// 会话清除触发来源标识
    private let ko_sessionClearSourceLogout = "logout"
    private let ko_sessionClearSourceToC    = "toc"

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

    public func ko_webShellViewDidLoad() {
        ko_applySurfaceState(entering: true)
        ko_dispatchShellLifecycleAction(phase: "enter")
    }

    public func ko_webShellDeinitCleanup() {
        ko_applySurfaceState(entering: false)
    }

    public func ko_startupSplashImageAssetName() -> String {
        return ko_surface.ko_bStartupBgName
    }

    public func ko_appStoreListingIdentifier() -> String {
        return ko_surface.ko_appId
    }

    public func ko_clearUserSessionForLogout() {
        ko_routeSessionClear(source: ko_sessionClearSourceLogout)
    }

    public func ko_clearUserSessionForToC() {
        ko_routeSessionClear(source: ko_sessionClearSourceToC)
    }

    public func ko_runSilenceReLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        let inviteCode: String? = nil
        ko_loginScene.ko_manualLogin(inviteCode: inviteCode) { result in
            completion(result)
        }
    }

    public func ko_applyWebLanguageCode(_ code: String) {
        ko_language.ko_applyLanguageCode(code)
    }

    public func ko_trackCreateOrderAnalyticsEvent() {
        let actions: [String: () -> Void] = [
            "createOrder": { [self] in self.ko_createOrder.ko_trackCreateOrderCreation() }
        ]
        actions["createOrder"]?()
    }

    public func ko_configureIapOrderJsonSink(_ handler: @escaping (String) -> Void) {
        ko_iap.ko_configureOrderJsonLogSink(handler)
    }

    public func ko_startIapPurchase(parameters: [String: String], completion: @escaping (_ status: String, _ payload: Any?) -> Void) {
        ko_iap.ko_executePurchase(parameters: parameters, completion: completion)
    }

    // MARK: - Private Helpers

    /// 根据进入/退出状态切换壳可见性标记
    private func ko_applySurfaceState(entering: Bool) {
        ko_surface.ko_inWeb = entering
    }

    /// 根据生命周期阶段分发附加初始化动作
    private func ko_dispatchShellLifecycleAction(phase: String) {
        guard phase == "enter" else { return }
        ko_iap.ko_warmInAppPurchaseStack()
    }

    /// 根据来源标识统一路由会话清除操作
    private func ko_routeSessionClear(source: String) {
        let validSources = [ko_sessionClearSourceLogout, ko_sessionClearSourceToC]
        guard validSources.contains(source) else { return }
        ko_session.ko_clearUserSession()
    }
}
