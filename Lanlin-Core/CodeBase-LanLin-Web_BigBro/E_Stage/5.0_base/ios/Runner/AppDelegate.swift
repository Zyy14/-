
// MARK: - A面为Flutter时使用
// Flutter A面开始
///*
import Flutter
import UIKit
import AppsFlyerLib
import RongIMLibCore
import MMKV

@main
@objc class AppDelegate: FlutterAppDelegate {

    let ko_store = KoAppStore()

    private let ko_crypto = KoCryptoAdapter.ko_shared
    lazy var ko_networkMiddleware = KoNetworkMiddleware(crypto: ko_crypto)
    private lazy var ko_configRepo = KoConfigRepository()
    private lazy var ko_userRepo = KoUserRepository(keychain: KoKeychainAdapter.ko_shared)
    private lazy var ko_orderRepo = KoOrderRepository()

    private lazy var ko_authMiddleware: KoAuthMiddleware = {
        let m = KoAuthMiddleware(network: ko_networkMiddleware,
                                 configRepo: ko_configRepo,
                                 userRepo: ko_userRepo,
                                 crypto: ko_crypto)
        m.ko_pushMiddleware = KoRemotePushMiddleware.ko_shared
        m.ko_showHud = { KoHUDAdapter.ko_show() }
        m.ko_dismissHud = { KoHUDAdapter.ko_dismiss() }
        m.ko_switchToWebView = { [weak self] bindMap in
            guard let self = self else { return }
            let factory = KoViewControllerFactory(store: self.ko_store)
            factory.ko_methonSwitchToWebView(bindMap: bindMap)
        }
        m.ko_postBindNotification = { userInfo in
            NotificationCenter.default.post(
                name: Notification.Name(rawValue: "BindInviteCodeNotification"),
                object: nil,
                userInfo: userInfo
            )
        }
        return m
    }()

    private lazy var ko_iapMiddleware = KoIAPMiddleware(orderRepository: ko_orderRepo,
                                                        network: ko_networkMiddleware)

    private lazy var ko_analyticsMiddleware = KoAnalyticsMiddleware(network: ko_networkMiddleware)

    private var ko_rootViewController: FlutterViewController?

    override func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
    ) -> Bool {
        MMKV.initialize(rootDir: nil)
        GeneratedPluginRegistrant.register(with: self)

        ko_rootViewController = window?.rootViewController as? FlutterViewController

        ko_store.ko_addMiddleware(ko_networkMiddleware)
        ko_store.ko_addMiddleware(ko_authMiddleware)
        ko_iapMiddleware.ko_analyticsMiddleware = ko_analyticsMiddleware
        ko_store.ko_addMiddleware(ko_iapMiddleware)
        ko_store.ko_addMiddleware(ko_analyticsMiddleware)
        ko_store.ko_addMiddleware(KoRemotePushMiddleware.ko_shared)

        ko_store.ko_addReducer(KoAuthReducer())
        ko_store.ko_addReducer(KoConfigReducer())
        ko_store.ko_addReducer(KoIAPReducer())
        ko_store.ko_addReducer(KoWebReducer())

        ko_store.ko_dispatch(.iap(.warmUp))

        window?.backgroundColor = .white
        window?.rootViewController = KoLoginViewController(store: ko_store)
        window?.makeKeyAndVisible()

        KoRemotePushMiddleware.ko_shared.ko_registerPush(networkMiddleware: ko_networkMiddleware)

        return super.application(application, didFinishLaunchingWithOptions: launchOptions)
    }

    override func application(_ app: UIApplication,
                     open url: URL,
                     options: [UIApplication.OpenURLOptionsKey : Any] = [:]) -> Bool {
        AppsFlyerLib.shared().handleOpen(url, options: options)
        return true
    }

    override func application(_ application: UIApplication,
                     continue userActivity: NSUserActivity,
                     restorationHandler: @escaping ([UIUserActivityRestoring]?) -> Void) -> Bool {
        AppsFlyerLib.shared().continue(userActivity, restorationHandler: nil)
        return true
    }

    override func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
        RCCoreClient.shared().setDeviceTokenData(deviceToken)
    }

    func changeRootViewController() {
        if KoApp.default.ko_userId.count > 0 && KoApp.default.ko_token.count > 0 {
            print("id" + KoApp.default.ko_userId) // 搜索[用户id]
            guard let flutterVC = ko_rootViewController else { return }
            window?.rootViewController = flutterVC
        } else {
            window?.rootViewController = KoLoginViewController(store: ko_store)
        }
    }
}
//*/
// Flutter A面结束



// MARK: - A面为OC/Swift时使用
// OC/Swift A面开始
/*
import UIKit
import AppsFlyerLib
import RongIMLibCore
import MMKV

@main
class AppDelegate: UIResponder, UIApplicationDelegate {

    var window: UIWindow?
    let ko_store = KoAppStore()

    private let ko_crypto = KoCryptoAdapter.ko_shared
    lazy var ko_networkMiddleware = KoNetworkMiddleware(crypto: ko_crypto)
    private lazy var ko_configRepo = KoConfigRepository()
    private lazy var ko_userRepo = KoUserRepository(keychain: KoKeychainAdapter.ko_shared)
    private lazy var ko_orderRepo = KoOrderRepository()

    private lazy var ko_authMiddleware: KoAuthMiddleware = {
        let m = KoAuthMiddleware(network: ko_networkMiddleware,
                                 configRepo: ko_configRepo,
                                 userRepo: ko_userRepo,
                                 crypto: ko_crypto)
        m.ko_pushMiddleware = KoRemotePushMiddleware.ko_shared
        m.ko_showHud = { KoHUDAdapter.ko_show() }
        m.ko_dismissHud = { KoHUDAdapter.ko_dismiss() }
        m.ko_switchToWebView = { [weak self] bindMap in
            guard let self = self else { return }
            let factory = KoViewControllerFactory(store: self.ko_store)
            factory.ko_switchToWebView(bindMap: bindMap)
        }
        m.ko_postBindNotification = { userInfo in
            NotificationCenter.default.post(
                name: Notification.Name(rawValue: "BindInviteCodeNotification"),
                object: nil,
                userInfo: userInfo
            )
        }
        return m
    }()

    private lazy var ko_iapMiddleware = KoIAPMiddleware(orderRepository: ko_orderRepo,
                                                        network: ko_networkMiddleware)

    private lazy var ko_analyticsMiddleware = KoAnalyticsMiddleware(network: ko_networkMiddleware)

    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {

        MMKV.initialize(rootDir: nil)

        ko_store.ko_addMiddleware(ko_networkMiddleware)
        ko_store.ko_addMiddleware(ko_authMiddleware)
        ko_iapMiddleware.ko_analyticsMiddleware = ko_analyticsMiddleware
        ko_store.ko_addMiddleware(ko_iapMiddleware)
        ko_store.ko_addMiddleware(ko_analyticsMiddleware)
        ko_store.ko_addMiddleware(KoRemotePushMiddleware.ko_shared)

        ko_store.ko_addReducer(KoAuthReducer())
        ko_store.ko_addReducer(KoConfigReducer())
        ko_store.ko_addReducer(KoIAPReducer())
        ko_store.ko_addReducer(KoWebReducer())

        ko_store.ko_dispatch(.iap(.warmUp))

        window = UIWindow(frame: UIScreen.main.bounds)
        window?.backgroundColor = .white
        window?.rootViewController = KoLoginViewController(store: ko_store)
        window?.makeKeyAndVisible()

        KoRemotePushMiddleware.ko_shared.ko_registerPush(networkMiddleware: ko_networkMiddleware)

        return true
    }

    func application(_ app: UIApplication,
                     open url: URL,
                     options: [UIApplication.OpenURLOptionsKey: Any] = [:]) -> Bool {
        AppsFlyerLib.shared().handleOpen(url, options: options)
        return true
    }

    func application(_ application: UIApplication,
                     continue userActivity: NSUserActivity,
                     restorationHandler: @escaping ([UIUserActivityRestoring]?) -> Void) -> Bool {
        AppsFlyerLib.shared().continue(userActivity, restorationHandler: nil)
        return true
    }

    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
        RCCoreClient.shared().setDeviceTokenData(deviceToken)
    }

    func changeRootViewController() {
        if KoApp.default.ko_userId.count > 0 && KoApp.default.ko_token.count > 0 {
            //TODO:替换为A面
            let root = UIViewController()
            root.title = KoApp.default.ko_userId // 搜索[用户id]
            window?.rootViewController = UINavigationController(rootViewController: root)
        } else {
            window?.rootViewController = KoLoginViewController(store: ko_store)
        }
    }
}
*/
// OC/Swift A面结束

