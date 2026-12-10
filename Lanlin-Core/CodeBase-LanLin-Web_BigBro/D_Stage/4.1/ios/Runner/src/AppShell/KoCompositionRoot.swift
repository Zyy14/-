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
        return KoAuthenticateUseCase(
            httpPosting: self.ko_networkClient,
            session: self.ko_userRepository,
            config: self.ko_configService,
            crypto: self.ko_networkClient,
            appState: KoApp.default,
            navigate: self,
            hud: self,
            push: KoRemotePushService.ko_shared,
            bindNotify: self
        )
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
        return KoLoginPresentationPrimaryAdapter(
            scene: self.ko_loginSceneAdapter,
            keychain: self.ko_keychain,
            session: self.ko_userRepository,
            inviteFlags: KoApp.default
        )
    }()

    public lazy var ko_webPresentationDrivingPort: KoWebPresentationDrivingPort = {
        return KoWebPresentationPrimaryAdapter(
            surface: KoApp.default,
            session: self.ko_userRepository,
            loginScene: self.ko_loginSceneAdapter,
            language: self.ko_languageService,
            createOrder: self.ko_analyticsService,
            iap: self.ko_iapService
        )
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
}

extension KoCompositionRoot: KoRootWindowNavigatingPort {
    public func ko_switchToWebView(bindMap: [String: Any]?) {
        /* 原实现保留：
        DispatchQueue.main.async {
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
            let vc = KoWebViewController(compositionRoot: self)
            if let map = bindMap { vc.ko_bindMap = map }
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: vc)
            appDelegate.window?.makeKeyAndVisible()
        }
        */
        let root = self
        let pendingMap = bindMap
        DispatchQueue.main.async {
            root.ko_performRootSwitch(bindMap: pendingMap)
        }
    }

    /// 在主线程执行根视图控制器切换
    func ko_performRootSwitch(bindMap: [String: Any]?) {
        let delegates: [UIApplicationDelegate?] = [UIApplication.shared.delegate]
        guard let appDelegate = delegates.compactMap({ $0 as? AppDelegate }).first else { return }
        let vc = ko_buildWebViewController(bindMap: bindMap)
        let nav = KoBaseNavigationController(rootViewController: vc)
        appDelegate.window?.rootViewController = nav
        appDelegate.window?.makeKeyAndVisible()
    }

    /// 构建并配置 WebViewController
    func ko_buildWebViewController(bindMap: [String: Any]?) -> KoWebViewController {
        let vc = KoWebViewController(compositionRoot: self)
        bindMap.map { vc.ko_bindMap = $0 }
        return vc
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
        /* 原实现保留：
        let name = Notification.Name(rawValue: "BindInviteCodeNotification")
        NotificationCenter.default.post(name: name, object: nil, userInfo: userInfo)
        */
        let dispatch: (NotificationCenter, [String: Any]?) -> Void = { center, info in
            center.post(name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil, userInfo: info)
        }
        dispatch(NotificationCenter.default, userInfo)
    }
}
