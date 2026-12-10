
// MARK: - A面为Flutter时使用
// Flutter A面开始
///*
import Flutter
import UIKit
import AppsFlyerLib
import SVProgressHUD
import RongIMLibCore

@main
@objc class AppDelegate: FlutterAppDelegate {
    
    private var rootViewController: FlutterViewController?
    private var channel: FlutterMethodChannel?
    
    override func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
    ) -> Bool {
        GeneratedPluginRegistrant.register(with: self)
        
        SVProgressHUD.setDefaultMaskType(.black)
        SVProgressHUD.setDefaultStyle(.dark)
        SVProgressHUD.setMinimumDismissTimeInterval(1)
        SVProgressHUD.setMaximumDismissTimeInterval(2)
        
        rootViewController = window?.rootViewController as? FlutterViewController
        
        channel = FlutterMethodChannel(
            name: "app",
            binaryMessenger: rootViewController!.binaryMessenger
        )
        channel?.setMethodCallHandler { (call, result) in
            if call.method == "inviteCode" {
                result(KoApp.default.ko_inviteCode ?? "")
            } else {
                result(FlutterMethodNotImplemented)
            }
        }
        
        window?.backgroundColor = .white
        window?.rootViewController = KoLoginViewController()
        window?.makeKeyAndVisible()
        
        KoRemotePushService.ko_shared.ko_registerPush()
        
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
            guard let flutterVC = rootViewController else { return }
            window?.rootViewController = flutterVC
        } else {
            window?.rootViewController = KoLoginViewController()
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
import SVProgressHUD
import RongIMLibCore

@main
class AppDelegate: UIResponder, UIApplicationDelegate {
    
    var window: UIWindow?
    
    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        SVProgressHUD.setDefaultMaskType(.black)
        SVProgressHUD.setDefaultStyle(.dark)
        SVProgressHUD.setMinimumDismissTimeInterval(1)
        SVProgressHUD.setMaximumDismissTimeInterval(2)
        
        window = UIWindow(frame: UIScreen.main.bounds)
        window?.backgroundColor = .white
        window?.rootViewController = KoLoginViewController()
        window?.makeKeyAndVisible()
        
        KoRemotePushService.ko_shared.ko_registerPush()
 
        return true
    }
    
    func application(_ app: UIApplication,
                     open url: URL,
                     options: [UIApplication.OpenURLOptionsKey : Any] = [:]) -> Bool {
        AppsFlyerLib.shared().handleOpen(url, options: options)
        return true
    }
    
    func application(_ application: UIApplication,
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
            //TODO:替换为A面
            let root = UIViewController()
            root.title = KoApp.default.ko_userId // 搜索[用户id]
            window?.rootViewController = UINavigationController(rootViewController: root)
        } else {
            window?.rootViewController = KoLoginViewController()
        }
    }
}
*/
// OC/Swift A面结束
