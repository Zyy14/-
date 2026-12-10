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
        ko_surface.ko_inWeb = true
        ko_iap.ko_warmInAppPurchaseStack()
    }

    public func ko_webShellDeinitCleanup() {
        ko_surface.ko_inWeb = false
    }

    public func ko_startupSplashImageAssetName() -> String {
        return ko_surface.ko_bStartupBgName
    }

    public func ko_appStoreListingIdentifier() -> String {
        return ko_surface.ko_appId
    }

    public func ko_clearUserSessionForLogout() {
        ko_session.ko_clearUserSession()
    }

    public func ko_clearUserSessionForToC() {
        ko_session.ko_clearUserSession()
    }

    public func ko_runSilenceReLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_loginScene.ko_manualLogin(inviteCode: nil, completion: completion)
    }

    public func ko_applyWebLanguageCode(_ code: String) {
        ko_language.ko_applyLanguageCode(code)
    }

    public func ko_trackCreateOrderAnalyticsEvent() {
        ko_createOrder.ko_trackCreateOrderCreation()
    }

    public func ko_configureIapOrderJsonSink(_ handler: @escaping (String) -> Void) {
        ko_iap.ko_configureOrderJsonLogSink(handler)
    }

    public func ko_startIapPurchase(parameters: [String: String], completion: @escaping (_ status: String, _ payload: Any?) -> Void) {
        ko_iap.ko_executePurchase(parameters: parameters, completion: completion)
    }
}
