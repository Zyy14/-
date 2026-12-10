//
//  KoCompositionRoot.swift
//  Runner
//
//  组合根（Composition Root）：唯一装配点，无全局 service locator。
//  由 AppDelegate 持有单例引用；其余代码通过构造注入或从宿主取得 root。
//

import Foundation
import UIKit
import SVProgressHUD

/// 登录展示适配器组装上下文（B2-数据结构重组）
private struct KoLoginAdapterContext {
    let scene: KoLoginScenePrimaryAdapter
    let keychain: KoKeychain
    let session: KoUserRepository
}

/// Web展示适配器组装上下文（B2-数据结构重组）
private struct KoWebAdapterContext {
    let session: KoUserRepository
    let scene: KoLoginScenePrimaryAdapter
    let language: KoLanguageManager
    let analytics: KoAnalyticsManager
    let iap: KoIAPService
}

public class KoCompositionRoot {

    // MARK: - Infrastructure

    public lazy var ko_encryption: KoEncryption = {
        return KoEncryption()
    }()

    public lazy var ko_networkClient: KoNetworkClient = {
        return KoNetworkClient(encryption: self.ko_encryption)
    }()

    public lazy var ko_keychain: KoKeychain = {
        return KoKeychain()
    }()

    public lazy var ko_userRepository: KoUserRepository = {
        return KoUserRepository(keychain: self.ko_keychain)
    }()

    public lazy var ko_configRepository: KoConfigRepository = {
        return KoConfigRepository()
    }()

    public lazy var ko_orderRepository: KoOrderRepository = {
        return KoOrderRepository()
    }()

    // MARK: - Web bridge（脚本 / 回调 / 原生能力）

    public lazy var ko_webScriptInjectionBuilder: KoWebScriptInjectionBuilder = {
        return KoWebScriptInjectionBuilder(httpHeaders: self.ko_networkClient)
    }()

    public lazy var ko_webJavaScriptCallbackBuilder: KoWebJavaScriptCallbackBuilder = {
        return KoWebJavaScriptCallbackBuilder(scriptInjection: self.ko_webScriptInjectionBuilder)
    }()

    public lazy var ko_webNativeCapabilityService: KoWebNativeCapabilityService = {
        return KoWebNativeCapabilityService(purchaseAnalytics: self.ko_analyticsService)
    }()

    public lazy var ko_webShellSimpleWebAfPort: KoWebShellSimpleWebAfPort = {
        return KoApp.default
    }()

    /// 根窗口切换端口：与 `KoAuthenticateUseCase` 共用组合根本身，避免额外 Adapter。
    public var ko_rootWindowNavigatingPort: KoRootWindowNavigatingPort {
        return self
    }

    // MARK: - Use cases

    public lazy var ko_loadAppConfigUseCase: KoLoadAppConfigUseCase = {
        return KoLoadAppConfigUseCase(
            httpPosting: self.ko_networkClient,
            configRepository: self.ko_configRepository,
            symmetricDecrypt: self.ko_encryption,
            shellConfig: KoApp.default
        )
    }()

    public lazy var ko_configService: KoConfigService = {
        return KoConfigService(useCase: self.ko_loadAppConfigUseCase)
    }()

    public lazy var ko_authenticateUseCase: KoAuthenticateUseCase = {
        return self.ko_buildAuthenticateUseCase()
    }()

    public lazy var ko_authService: KoAuthService = {
        return KoAuthService(useCase: self.ko_authenticateUseCase)
    }()

    // MARK: - Primary adapter（登录场景）

    private lazy var ko_loginSceneAdapter: KoLoginScenePrimaryAdapter = {
        return KoLoginScenePrimaryAdapter(configFacade: self.ko_configService, authFacade: self.ko_authService)
    }()

    public lazy var ko_loginSceneDrivingPort: KoLoginSceneDrivingPort = {
        return self.ko_loginSceneAdapter
    }()

    public lazy var ko_loginInviteFlagsPort: KoLoginInviteAndFlagsPort = {
        return KoApp.default
    }()

    public lazy var ko_loginAnalyticsTrackingPort: KoLoginAnalyticsTrackingPort = {
        return self.ko_analyticsService
    }()

    public lazy var ko_loginLocalizationReadingPort: KoLoginLocalizationReadingPort = {
        return self.ko_languageService
    }()

    public lazy var ko_loginPresentationDrivingPort: KoLoginPresentationDrivingPort = {
        let ctx = KoLoginAdapterContext(
            scene: self.ko_loginSceneAdapter,
            keychain: self.ko_keychain,
            session: self.ko_userRepository
        )
        return self.ko_buildLoginPresentationAdapter(ctx)
    }()

    public lazy var ko_webPresentationDrivingPort: KoWebPresentationDrivingPort = {
        let ctx = KoWebAdapterContext(
            session: self.ko_userRepository,
            scene: self.ko_loginSceneAdapter,
            language: self.ko_languageService,
            analytics: self.ko_analyticsService,
            iap: self.ko_iapService
        )
        return self.ko_buildWebPresentationAdapter(ctx)
    }()

    // MARK: - Other services

    public lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoAnalyticsManager(networkClient: self.ko_networkClient)
    }()

    public lazy var ko_iapService: KoIAPService = {
        return KoIAPService(
            orderRepository: self.ko_orderRepository,
            analytics: self.ko_analyticsService,
            networkClient: self.ko_networkClient
        )
    }()

    public lazy var ko_languageService: KoLanguageManager = {
        return KoLanguageManager()
    }()

    public lazy var ko_deviceInfoHelper: KoDeviceInfoHelper = {
        return KoDeviceInfoHelper()
    }()

    // MARK: - Private builders（A2-调用方式变换，C2-工厂模式）

    /// 通过工厂方法将认证用例的多依赖组装与属性声明解耦
    private func ko_buildAuthenticateUseCase() -> KoAuthenticateUseCase {
        return KoAuthenticateUseCase(
            httpPosting: ko_networkClient,
            session: ko_userRepository,
            config: ko_configService,
            crypto: ko_networkClient,
            appState: KoApp.default,
            navigate: self,
            hud: self,
            push: KoRemotePushService.ko_shared,
            bindNotify: self
        )
    }

    /// 通过上下文结构驱动登录展示适配器的组装
    private func ko_buildLoginPresentationAdapter(_ ctx: KoLoginAdapterContext) -> KoLoginPresentationDrivingPort {
        return KoLoginPresentationPrimaryAdapter(
            scene: ctx.scene,
            keychain: ctx.keychain,
            session: ctx.session,
            inviteFlags: KoApp.default
        )
    }

    /// 通过上下文结构驱动 Web 展示适配器的组装
    private func ko_buildWebPresentationAdapter(_ ctx: KoWebAdapterContext) -> KoWebPresentationDrivingPort {
        return KoWebPresentationPrimaryAdapter(
            surface: KoApp.default,
            session: ctx.session,
            loginScene: ctx.scene,
            language: ctx.language,
            createOrder: ctx.analytics,
            iap: ctx.iap
        )
    }
}

extension KoCompositionRoot: KoRootWindowNavigatingPort {
    public func ko_switchToWebView(bindMap: [String: Any]?) {
        DispatchQueue.main.async {
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
            self.ko_applyWebRootTransition(to: appDelegate.window, bindMap: bindMap)
        }
    }

    /// 在指定窗口上执行根控制器切换（E1-声明式配置，A1-执行顺序重组）
    private func ko_applyWebRootTransition(to window: UIWindow?, bindMap: [String: Any]?) {
        let vc = KoWebViewController(compositionRoot: self)
        bindMap.map { vc.ko_bindMap = $0 }
        window?.rootViewController = KoBaseNavigationController(rootViewController: vc)
        window?.makeKeyAndVisible()
    }
}

extension KoCompositionRoot: KoHudPresentingPort {
    public func ko_showHud() {
        SVProgressHUD.show()
    }

    public func ko_dismissHud() {
        SVProgressHUD.dismiss()
    }
}

extension KoCompositionRoot: KoBindInviteNotificationPort {
    public func ko_postBindInviteCodeNotification(userInfo: [String: Any]?) {
        let center = NotificationCenter.default
        center.post(
            name: Notification.Name(rawValue: "BindInviteCodeNotification"),
            object: nil,
            userInfo: userInfo
        )
    }
}
