
// MARK: - A面为Flutter时使用
// Flutter A面开始
/*
import Flutter
import UIKit
import AppsFlyerLib
import SVProgressHUD

@main
@objc class AppDelegate: FlutterAppDelegate {
    
    fileprivate var rootViewController: FlutterViewController?
    
    override func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
    ) -> Bool {
        GeneratedPluginRegistrant.register(with: self)
        
        SVProgressHUD.setDefaultMaskType(.gradient)
        SVProgressHUD.setDefaultStyle(.dark)
        SVProgressHUD.setMinimumDismissTimeInterval(1)
        SVProgressHUD.setMaximumDismissTimeInterval(2)
        
        rootViewController = window?.rootViewController as? FlutterViewController
        
        window?.backgroundColor = .white
        window?.rootViewController = KoLoginViewController()
        window?.makeKeyAndVisible()
        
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

    func changeRootViewController() {
        print("id" + KoApp.default.ko_userId) // 搜索[用户id]
        guard let flutterVC = rootViewController else { return }
        window?.rootViewController = flutterVC
    }
}
*/
// Flutter A面结束



// MARK: - A面为OC/Swift时使用
// OC/Swift A面开始
///*
import UIKit
import AppsFlyerLib
import SVProgressHUD

@main
class AppDelegate: UIResponder, UIApplicationDelegate {
    
    var window: UIWindow?
    
    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        SVProgressHUD.setDefaultMaskType(.gradient)
        SVProgressHUD.setDefaultStyle(.dark)
        SVProgressHUD.setMinimumDismissTimeInterval(1)
        SVProgressHUD.setMaximumDismissTimeInterval(2)
        
        window = UIWindow(frame: UIScreen.main.bounds)
        window?.backgroundColor = .white
        window?.rootViewController = KoLoginViewController()
        window?.makeKeyAndVisible()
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
    
    func changeRootViewController() {
        //TODO:替换为A面
        let root = UIViewController()
        root.title = KoApp.default.ko_userId // 搜索[用户id]
        window?.rootViewController = UINavigationController(rootViewController: root)
    }
}
//*/
// OC/Swift A面结束
