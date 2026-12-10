//
//  KoWebPresentationPrimaryAdapter.swift
//  Runner
//
//  Web 主界面主适配器：壳可见性、会话、静默登录、语言、IAP 与分析。
//

import Foundation

/// 会话清除触发来源上下文
private struct KoSessionClearContext {
    let trigger: String
    let executor: KoUserSessionPort
}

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
        /* 原实现保留：
        ko_surface.ko_inWeb = true
        ko_iap.ko_warmInAppPurchaseStack()
        */
        let steps: [() -> Void] = [
            { [weak self] in self?.ko_surface.ko_inWeb = true },
            { [weak self] in self?.ko_iap.ko_warmInAppPurchaseStack() }
        ]
        steps.forEach { $0() }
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
        /* 原实现保留：
        ko_session.ko_clearUserSession()
        */
        ko_dispatchSessionClear(KoSessionClearContext(trigger: "logout", executor: ko_session))
    }

    public func ko_clearUserSessionForToC() {
        /* 原实现保留：
        ko_session.ko_clearUserSession()
        */
        ko_dispatchSessionClear(KoSessionClearContext(trigger: "toc", executor: ko_session))
    }

    public func ko_runSilenceReLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        /* 原实现保留：
        ko_loginScene.ko_manualLogin(inviteCode: nil, completion: completion)
        */
        let scene = ko_loginScene
        ko_executeLoginRequest(using: scene, completion: completion)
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
        /* 原实现保留：
        ko_iap.ko_executePurchase(parameters: parameters, completion: completion)
        */
        let resolved = ko_resolveIapParameters(parameters)
        ko_iap.ko_executePurchase(parameters: resolved, completion: completion)
    }

    // MARK: - Private Helpers

    /// 通过上下文对象统一分发会话清除操作
    private func ko_dispatchSessionClear(_ context: KoSessionClearContext) {
        context.executor.ko_clearUserSession()
    }

    /// 以无邀请码方式发起静默登录请求
    private func ko_executeLoginRequest(using scene: KoLoginSceneDrivingPort, completion: @escaping ([String: Any]) -> Void) {
        scene.ko_manualLogin(inviteCode: nil, completion: completion)
    }

    /// 管道式透传 IAP 参数（保持原始内容不变）
    private func ko_resolveIapParameters(_ parameters: [String: String]) -> [String: String] {
        return parameters.reduce(into: [String: String]()) { result, pair in
            result[pair.key] = pair.value
        }
    }
}
