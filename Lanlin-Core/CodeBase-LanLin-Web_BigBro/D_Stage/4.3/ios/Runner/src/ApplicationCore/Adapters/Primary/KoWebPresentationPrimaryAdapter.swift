//
//  KoWebPresentationPrimaryAdapter.swift
//  Runner
//
//  Web 主界面主适配器：壳可见性、会话、静默登录、语言、IAP 与分析。
//

import Foundation

// MARK: - IAP 购买请求 Builder

/// 以 Builder 模式封装 IAP 购买参数与回调，替代直接透传
private class KoIapPurchaseRequestBuilder {
    private var ko_parameters: [String: String] = [:]
    private var ko_completion: ((_ status: String, _ payload: Any?) -> Void)?

    func ko_withParameters(_ params: [String: String]) -> KoIapPurchaseRequestBuilder {
        ko_parameters = params
        return self
    }

    func ko_withCompletion(_ block: @escaping (_ status: String, _ payload: Any?) -> Void) -> KoIapPurchaseRequestBuilder {
        ko_completion = block
        return self
    }

    /// 将构建结果提交给 IAP 端口执行
    func ko_submit(to iap: KoWebIapCheckoutPort) {
        guard let completion = ko_completion else { return }
        iap.ko_executePurchase(parameters: ko_parameters, completion: completion)
    }
}

// MARK: - 会话清除操作描述

/// 描述会话清除来源，通过统一派发替代多处直接调用
private struct KoSessionClearDescriptor {
    let ko_trigger: String
    let ko_execute: () -> Void

    func ko_dispatch() {
        ko_execute()
    }
}

// MARK: - KoWebPresentationPrimaryAdapter

public class KoWebPresentationPrimaryAdapter: KoWebPresentationDrivingPort {

    private let ko_surface: KoWebSurfaceStatePort
    private let ko_session: KoUserSessionPort
    private let ko_loginScene: KoLoginSceneDrivingPort
    private let ko_language: KoWebLanguageApplyingPort
    private let ko_createOrder: KoWebAnalyticsCreateOrderTrackingPort
    private let ko_iap: KoWebIapCheckoutPort

    /// 生命周期激活动作表：每项为一个执行闭包，viewDidLoad 时统一遍历执行
    private lazy var ko_activationActions: [() -> Void] = {
        let surface = self.ko_surface
        let iap = self.ko_iap
        return [
            { surface.ko_inWeb = true },
            { iap.ko_warmInAppPurchaseStack() }
        ]
    }()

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

    // MARK: - 生命周期

    public func ko_webShellViewDidLoad() {
        ko_activationActions.forEach { $0() }
    }

    public func ko_webShellDeinitCleanup() {
        ko_surface.ko_inWeb = false
    }

    // MARK: - Surface 信息查询

    public func ko_startupSplashImageAssetName() -> String {
        return ko_surface.ko_bStartupBgName
    }

    public func ko_appStoreListingIdentifier() -> String {
        return ko_surface.ko_appId
    }

    // MARK: - 会话管理（操作描述符派发）

    public func ko_clearUserSessionForLogout() {
        ko_makeSessionClearDescriptor(trigger: "logout").ko_dispatch()
    }

    public func ko_clearUserSessionForToC() {
        ko_makeSessionClearDescriptor(trigger: "toc").ko_dispatch()
    }

    /// 构造会话清除描述符，统一封装清除行为
    private func ko_makeSessionClearDescriptor(trigger: String) -> KoSessionClearDescriptor {
        let session = ko_session
        return KoSessionClearDescriptor(ko_trigger: trigger) {
            session.ko_clearUserSession()
        }
    }

    // MARK: - 静默重登录

    public func ko_runSilenceReLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_dispatchSilentLogin(completion: completion)
    }

    /// 通过中间分发方法调用登录场景，解耦直接依赖
    private func ko_dispatchSilentLogin(completion: @escaping ([String: Any]) -> Void) {
        ko_loginScene.ko_manualLogin(inviteCode: nil, completion: completion)
    }

    // MARK: - 语言应用

    public func ko_applyWebLanguageCode(_ code: String) {
        ko_language.ko_applyLanguageCode(code)
    }

    // MARK: - 分析埋点

    public func ko_trackCreateOrderAnalyticsEvent() {
        ko_createOrder.ko_trackCreateOrderCreation()
    }

    // MARK: - IAP

    public func ko_configureIapOrderJsonSink(_ handler: @escaping (String) -> Void) {
        ko_iap.ko_configureOrderJsonLogSink(handler)
    }

    public func ko_startIapPurchase(parameters: [String: String], completion: @escaping (_ status: String, _ payload: Any?) -> Void) {
        KoIapPurchaseRequestBuilder()
            .ko_withParameters(parameters)
            .ko_withCompletion(completion)
            .ko_submit(to: ko_iap)
    }
}
