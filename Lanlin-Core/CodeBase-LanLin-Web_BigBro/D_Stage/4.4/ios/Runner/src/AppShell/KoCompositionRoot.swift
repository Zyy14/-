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

    /// E2-实现技巧变化：将多个分散参数聚合后统一分发给构造函数
    private func ko_buildAuthenticateUseCase() -> KoAuthenticateUseCase {
        let deps: [String: Any] = [
            "net": ko_networkClient,
            "user": ko_userRepository,
            "cfg": ko_configService,
            "push": KoRemotePushService.ko_shared
        ]
        let net = deps["net"] as! KoNetworkClient
        let user = deps["user"] as! KoUserRepository
        let cfg = deps["cfg"] as! KoConfigService
        let push = deps["push"] as! KoRemotePushService
        return KoAuthenticateUseCase(
            httpPosting: net,
            session: user,
            config: cfg,
            crypto: net,
            appState: KoApp.default,
            navigate: self,
            hud: self,
            push: push,
            bindNotify: self
        )
    }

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
            createOrder: self.ko_analyticsService
        )
    }()

    // MARK: - Other services

    public lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoAnalyticsManager(networkClient: self.ko_networkClient)
    }()

    public lazy var ko_languageService: KoLanguageManager = {
        return KoLanguageManager()
    }()

    public lazy var ko_deviceInfoHelper: KoDeviceInfoHelper = {
        return KoDeviceInfoHelper()
    }()
}

/// 封装根窗口装配参数，供 D1 封装级别调整使用
private struct KoWindowInstallContext {
    let root: KoCompositionRoot
    let bindMap: [String: Any]?
}

extension KoCompositionRoot: KoRootWindowNavigatingPort {
    public func ko_switchToWebView(bindMap: [String: Any]?) {
        
        let ctx = KoWindowInstallContext(root: self, bindMap: bindMap)
        DispatchQueue.main.async {
            self.ko_installRootWindow(ctx)
        }
    }

    /// 将装配上下文应用到根窗口
    private func ko_installRootWindow(_ ctx: KoWindowInstallContext) {
        let delegate = UIApplication.shared.delegate
        guard let appDelegate = delegate as? AppDelegate else { return }
        let vc = ko_buildWebViewController(ctx)
        let nav = KoBaseNavigationController(rootViewController: vc)
        appDelegate.window?.rootViewController = nav
        appDelegate.window?.makeKeyAndVisible()
    }

    /// 从上下文构造并配置 WebViewController
    private func ko_buildWebViewController(_ ctx: KoWindowInstallContext) -> KoWebViewController {
        let vc = KoWebViewController(compositionRoot: ctx.root)
        if let map = ctx.bindMap {
            vc.ko_bindMap = map
        }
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
        
        ko_notificationPoster(for: "BindInviteCodeNotification")(userInfo)
    }

    /// 返回一个以给定名称向 NotificationCenter 发送通知的闭包（E3-链式抽象）
    private func ko_notificationPoster(for rawName: String) -> ([String: Any]?) -> Void {
        let notifName = Notification.Name(rawValue: rawName)
        return { info in
            NotificationCenter.default.post(name: notifName, object: nil, userInfo: info)
        }
    }
}
