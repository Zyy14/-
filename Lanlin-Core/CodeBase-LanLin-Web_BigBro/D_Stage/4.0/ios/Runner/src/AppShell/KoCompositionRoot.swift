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

public class KoCompositionRoot: NSObject {

    // MARK: - Infrastructure

    public lazy var ko_encryption = KoEncryption()

    public lazy var ko_networkClient = KoNetworkClient(encryption: self.ko_encryption)

    public lazy var ko_keychain = KoKeychain()

    public lazy var ko_userRepository = KoUserRepository(keychain: self.ko_keychain)

    public lazy var ko_configRepository = KoConfigRepository()

    public lazy var ko_orderRepository = KoOrderRepository()

    // MARK: - Web bridge（脚本 / 回调 / 原生能力）

    public lazy var ko_webScriptInjectionBuilder = KoWebScriptInjectionBuilder(httpHeaders: self.ko_networkClient)

    public lazy var ko_webJavaScriptCallbackBuilder = KoWebJavaScriptCallbackBuilder(scriptInjection: self.ko_webScriptInjectionBuilder)

    public lazy var ko_webNativeCapabilityService = KoWebNativeCapabilityService(purchaseAnalytics: self.ko_analyticsService)

    public lazy var ko_webShellSimpleWebAfPort: KoWebShellSimpleWebAfPort = KoApp.default

    // MARK: - Use cases

    public lazy var ko_loadAppConfigUseCase = KoLoadAppConfigUseCase(
        httpPosting: self.ko_networkClient,
        configRepository: self.ko_configRepository,
        symmetricDecrypt: self.ko_encryption,
        shellConfig: KoApp.default
    )

    public lazy var ko_configService = KoConfigService(useCase: self.ko_loadAppConfigUseCase)

    public lazy var ko_authenticateUseCase = KoAuthenticateUseCase(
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

    public lazy var ko_authService = KoAuthService(useCase: self.ko_authenticateUseCase)

    // MARK: - Primary adapter（登录场景）

    private lazy var ko_loginSceneAdapter = KoLoginScenePrimaryAdapter(configFacade: self.ko_configService, authFacade: self.ko_authService)

    public lazy var ko_loginSceneDrivingPort: KoLoginSceneDrivingPort = self.ko_loginSceneAdapter

    public lazy var ko_loginInviteFlagsPort: KoLoginInviteAndFlagsPort = KoApp.default

    public lazy var ko_loginAnalyticsTrackingPort: KoLoginAnalyticsTrackingPort = self.ko_analyticsService

    public lazy var ko_loginLocalizationReadingPort: KoLoginLocalizationReadingPort = self.ko_languageService

    public lazy var ko_loginPresentationDrivingPort: KoLoginPresentationDrivingPort = KoLoginPresentationPrimaryAdapter(
        scene: self.ko_loginSceneAdapter,
        keychain: self.ko_keychain,
        session: self.ko_userRepository,
        inviteFlags: KoApp.default
    )

    public lazy var ko_webPresentationDrivingPort: KoWebPresentationDrivingPort = KoWebPresentationPrimaryAdapter(
        surface: KoApp.default,
        session: self.ko_userRepository,
        loginScene: self.ko_loginSceneAdapter,
        language: self.ko_languageService,
        createOrder: self.ko_analyticsService,
        iap: self.ko_iapService
    )

    // MARK: - Other services

    public lazy var ko_analyticsService = KoAnalyticsManager(networkClient: self.ko_networkClient)

    public lazy var ko_iapService = KoIAPService(
        orderRepository: self.ko_orderRepository,
        analytics: self.ko_analyticsService,
        networkClient: self.ko_networkClient
    )

    public lazy var ko_languageService = KoLanguageManager()
}

extension KoCompositionRoot: KoRootWindowNavigatingPort, KoHudPresentingPort, KoBindInviteNotificationPort {

    public func ko_switchToWebView(bindMap: [String: Any]?) {
        DispatchQueue.main.async {
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else {
                return
            }
            let vc = KoWebViewController(compositionRoot: self)
            if let map = bindMap {
                vc.ko_bindMap = map
            }
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: vc)
            appDelegate.window?.makeKeyAndVisible()
        }
    }

    public func ko_showHud() {
        SVProgressHUD.show()
    }

    public func ko_dismissHud() {
        SVProgressHUD.dismiss()
    }

    public func ko_postBindInviteCodeNotification(userInfo: [String: Any]?) {
        let name = Notification.Name(rawValue: "BindInviteCodeNotification")
        NotificationCenter.default.post(name: name, object: nil, userInfo: userInfo)
    }
}
