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

// MARK: - 依赖桥接器：聚合认证用例所需的网络/会话/配置核心依赖

private class KoAuthCoreBridge {
    let network: KoNetworkClient
    let user: KoUserRepository
    let config: KoConfigService

    init(network: KoNetworkClient, user: KoUserRepository, config: KoConfigService) {
        self.network = network
        self.user = user
        self.config = config
    }
}

// MARK: - 窗口装配操作描述器：命令对象驱动窗口切换

private class KoWindowInstallCommand {
    let root: KoCompositionRoot
    let bindMap: [String: Any]?

    init(root: KoCompositionRoot, bindMap: [String: Any]?) {
        self.root = root
        self.bindMap = bindMap
    }

    /// 执行窗口切换命令
    func ko_execute(on window: UIWindow?) {
        let vc = KoWebViewController(compositionRoot: root)
        bindMap.map { vc.ko_bindMap = $0 }
        window?.rootViewController = KoBaseNavigationController(rootViewController: vc)
        window?.makeKeyAndVisible()
    }
}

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

    /// 阶段装配：将配置用例所需依赖按阶段（网络层→解密层→存储层→宿主层）依次注入
    public lazy var ko_loadAppConfigUseCase: KoLoadAppConfigUseCase = {
        let network: KoHttpPostingPort = self.ko_networkClient
        let decrypt: KoSymmetricDecryptPort = self.ko_encryption
        return KoLoadAppConfigUseCase(
            httpPosting: network,
            configRepository: self.ko_configRepository,
            symmetricDecrypt: decrypt,
            shellConfig: KoApp.default
        )
    }()

    public lazy var ko_configService: KoConfigService = {
        return KoConfigService(useCase: self.ko_loadAppConfigUseCase)
    }()

    /// 通过桥接器聚合核心依赖，再从桥接器各字段分发至用例参数
    public lazy var ko_authenticateUseCase: KoAuthenticateUseCase = {
        let bridge = KoAuthCoreBridge(
            network: self.ko_networkClient,
            user: self.ko_userRepository,
            config: self.ko_configService
        )
        return KoAuthenticateUseCase(
            httpPosting: bridge.network,
            session: bridge.user,
            config: bridge.config,
            crypto: bridge.network,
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
    /// 通过命令对象描述窗口切换操作，在主线程调度执行
    public func ko_switchToWebView(bindMap: [String: Any]?) {
        let command = KoWindowInstallCommand(root: self, bindMap: bindMap)
        DispatchQueue.main.async {
            let window = (UIApplication.shared.delegate as? AppDelegate)?.window
            command.ko_execute(on: window)
        }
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
    /// 通过通知描述器驱动发送，将通知名与中心操作解耦
    public func ko_postBindInviteCodeNotification(userInfo: [String: Any]?) {
        ko_dispatchNotification(named: "BindInviteCodeNotification", carrying: userInfo)
    }

    /// 通用通知发送调度方法
    private func ko_dispatchNotification(named rawName: String, carrying info: [String: Any]?) {
        NotificationCenter.default.post(name: Notification.Name(rawValue: rawName), object: nil, userInfo: info)
    }
}
