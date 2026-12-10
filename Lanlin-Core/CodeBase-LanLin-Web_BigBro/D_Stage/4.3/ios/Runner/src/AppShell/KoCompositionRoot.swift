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

public class KoCompositionRoot {

    // MARK: - Infrastructure

    public lazy var ko_networkClient: KoNetworkClient = {
        return KoNetworkClient(encryption: self.ko_encryption)
    }()

    public lazy var ko_encryption: KoEncryption = {
        return KoEncryption()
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
        return ko_buildLoadAppConfigUseCase()
    }()

    public lazy var ko_configService: KoConfigService = {
        return KoConfigService(useCase: self.ko_loadAppConfigUseCase)
    }()

    public lazy var ko_authenticateUseCase: KoAuthenticateUseCase = {
        return ko_buildAuthenticateUseCase()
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
        return ko_assembleLoginPresentationAdapter()
    }()

    public lazy var ko_webPresentationDrivingPort: KoWebPresentationDrivingPort = {
        return ko_assembleWebPresentationAdapter()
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

    // MARK: - Assembly helpers

    /// 分阶段持有依赖后构建配置用例
    private func ko_buildLoadAppConfigUseCase() -> KoLoadAppConfigUseCase {
        let network = ko_networkClient
        let crypto = ko_encryption
        let shellConfig: KoAppShellMutableConfigPort = KoApp.default
        return KoLoadAppConfigUseCase(
            httpPosting: network,
            configRepository: ko_configRepository,
            symmetricDecrypt: crypto,
            shellConfig: shellConfig
        )
    }

    /// 通过依赖聚合分阶段构建认证用例
    private func ko_buildAuthenticateUseCase() -> KoAuthenticateUseCase {
        let network = ko_networkClient
        let notifiers: (KoRootWindowNavigatingPort, KoHudPresentingPort, KoBindInviteNotificationPort) = (self, self, self)
        return KoAuthenticateUseCase(
            httpPosting: network,
            session: ko_userRepository,
            config: ko_configService,
            crypto: network,
            appState: KoApp.default,
            navigate: notifiers.0,
            hud: notifiers.1,
            push: KoRemotePushService.ko_shared,
            bindNotify: notifiers.2
        )
    }

    /// 聚合登录展示适配器所需依赖后构建
    private func ko_assembleLoginPresentationAdapter() -> KoLoginPresentationDrivingPort {
        let scene = ko_loginSceneAdapter
        let inviteFlags: KoLoginInviteAndFlagsPort = KoApp.default
        return KoLoginPresentationPrimaryAdapter(
            scene: scene,
            keychain: ko_keychain,
            session: ko_userRepository,
            inviteFlags: inviteFlags
        )
    }

    /// 聚合 Web 展示适配器所需依赖后构建
    private func ko_assembleWebPresentationAdapter() -> KoWebPresentationDrivingPort {
        let sharedSession = ko_userRepository
        let sharedAnalytics = ko_analyticsService
        return KoWebPresentationPrimaryAdapter(
            surface: KoApp.default,
            session: sharedSession,
            loginScene: ko_loginSceneAdapter,
            language: ko_languageService,
            createOrder: sharedAnalytics,
            iap: ko_iapService
        )
    }
}

extension KoCompositionRoot: KoRootWindowNavigatingPort {
    public func ko_switchToWebView(bindMap: [String: Any]?) {
        let root = self
        DispatchQueue.main.async {
            let delegate = UIApplication.shared.delegate
            let isValid = delegate is AppDelegate
            guard isValid, let appDelegate = delegate as? AppDelegate else { return }
            root.ko_installWebRoot(in: appDelegate, bindMap: bindMap)
        }
    }

    /// 在 AppDelegate 窗口中安装 WebView 根控制器
    fileprivate func ko_installWebRoot(in appDelegate: AppDelegate, bindMap: [String: Any]?) {
        let vc = KoWebViewController(compositionRoot: self)
        bindMap.map { vc.ko_bindMap = $0 }
        let nav = KoBaseNavigationController(rootViewController: vc)
        appDelegate.window?.rootViewController = nav
        appDelegate.window?.makeKeyAndVisible()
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
        let dispatch: (NotificationCenter, [String: Any]?) -> Void = { nc, info in
            nc.post(name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil, userInfo: info)
        }
        dispatch(center, userInfo)
    }
}
