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
    /// 会话清除来源路由表
    private lazy var ko_sessionClearRoutes: [String: () -> Void] = {
        return [
            "logout": { [self] in ko_session.ko_clearUserSession() },
            "toc":    { [self] in ko_session.ko_clearUserSession() }
        ]
    }()

    public init(
        surface: KoWebSurfaceStatePort,
        session: KoUserSessionPort,
        loginScene: KoLoginSceneDrivingPort,
        language: KoWebLanguageApplyingPort,
        createOrder: KoWebAnalyticsCreateOrderTrackingPort
    ) {
        self.ko_surface = surface
        self.ko_session = session
        self.ko_loginScene = loginScene
        self.ko_language = language
        self.ko_createOrder = createOrder
    }

    // MARK: - 生命周期

    public func ko_webShellViewDidLoad() {
        
        let startupActions: [() -> Void] = [
            { [self] in ko_surface.ko_inWeb = true }
        ]
        startupActions.forEach { $0() }
    }

    public func ko_webShellDeinitCleanup() {
        ko_surface.ko_inWeb = false
    }

    // MARK: - Shell 资源

    public func ko_startupSplashImageAssetName() -> String {
        return ko_surface.ko_bStartupBgName
    }

    public func ko_appStoreListingIdentifier() -> String {
        return ko_surface.ko_appId
    }

    // MARK: - 会话管理

    public func ko_clearUserSessionForLogout() {
        
        ko_dispatchSessionClear(routeKey: "logout")
    }

    public func ko_clearUserSessionForToC() {
        
        ko_dispatchSessionClear(routeKey: "toc")
    }

    // MARK: - 登录

    public func ko_runSilenceReLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        
        let request = ko_buildSilentLoginRequest(completion: completion)
        ko_loginScene.ko_manualLogin(inviteCode: request.inviteCode, completion: request.completion)
    }

    // MARK: - 语言

    public func ko_applyWebLanguageCode(_ code: String) {
        ko_language.ko_applyLanguageCode(code)
    }

    // MARK: - 分析埋点

    public func ko_trackCreateOrderAnalyticsEvent() {
        ko_createOrder.ko_trackCreateOrderCreation()
    }
}

// MARK: - 会话分发

extension KoWebPresentationPrimaryAdapter {

    /// 通过路由表分发会话清除操作
    private func ko_dispatchSessionClear(routeKey: String) {
        ko_sessionClearRoutes[routeKey]?()
    }
}

// MARK: - 登录请求构建

extension KoWebPresentationPrimaryAdapter {

    /// 静默登录请求描述结构
    private struct KoSilentLoginRequest {
        let inviteCode: String?
        let completion: ([String: Any]) -> Void
    }

    /// 构建静默登录请求，inviteCode 固定为 nil
    private func ko_buildSilentLoginRequest(completion: @escaping ([String: Any]) -> Void) -> KoSilentLoginRequest {
        return KoSilentLoginRequest(inviteCode: nil, completion: completion)
    }
}

// MARK: - IAP 参数处理

extension KoWebPresentationPrimaryAdapter {

    /// 将外部传入的购买参数透传，保留扩展处理入口
    private func ko_resolvedPurchaseParameters(from parameters: [String: String]) -> [String: String] {
        return parameters.reduce(into: [String: String]()) { result, pair in
            result[pair.key] = pair.value
        }
    }
}
