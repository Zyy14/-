import UIKit
@preconcurrency import WebKit
import SafariServices
import StoreKit
import Cartography
import UserNotifications
import Network
import Photos

class KoWebViewController: KoBaseViewController, KoBridgeHostProtocol {

    let ko_store: KoAppStore
    var ko_bridgeChain: KoBridgeChain?
    var ko_scriptInjector: KoScriptInjector?

    public var ko_bindMap: [String: Any]?
    var ko_webView: KoWebView!

    var ko_progressView: KoProgressView?
    var ko_launchView: UIImageView?

    var ko_didMoveToMain = false
    var ko_jsWhenMoveToMain: String?

    var ko_edgePanGesture: UIScreenEdgePanGestureRecognizer?
    var ko_afConversionCheck = false
    var ko_didFinishLoad = false
    var ko_isRestoringOffset = false

    init(store: KoAppStore) {
        self.ko_store = store
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
        self.ko_store = appDelegate.ko_store
        super.init(coder: coder)
    }

    // MARK: - Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()

        if let info = ko_bindMap {
            ko_shellHandleBindMap(info)
        }

        navigationController?.setNavigationBarHidden(true, animated: false)
        KoApp.default.ko_inWeb = true
        KoApp.default.ko_onSimpleWebShow = { [weak self] show in
            let script = "innerWebShow('\(show ? "1" : "0")');"
            DispatchQueue.main.async {
                self?.ko_evaluateJavaScript(script, completion: nil)
            }
        }
        ko_setupInitialUI()
        ko_startNotificationObservers()
        ko_prepareConversion()
        ko_store.ko_dispatch(.iap(.warmUp))
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        UIApplication.shared.isIdleTimerDisabled = true
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
        KoApp.default.ko_inWeb = false
        ko_webView.removeObserver(self, forKeyPath: "estimatedProgress")
        ko_webView.scrollView.removeObserver(self, forKeyPath: "contentOffset")
        let ucc = ko_webView.configuration.userContentController
        ucc.removeAllUserScripts()
        for name in ["Logout", "OpenAppBrowser", "OpenLink", "LogPurchase",
                      "OpenAppStoreReview", "OpenAppSettings", "UpdateCoins",
                      "newTppClose", "openVipService", "recharge",
                      "DidMoveToMainPage", "EnableEdgePan", "OpenInternalWeb",
                      "CallNativeAction", "UpdateLanguage", "OpenAppPurchase"] {
            ucc.removeScriptMessageHandler(forName: name)
        }
        ko_webView.removeFromSuperview()
        ko_webView.stopLoading()
    }

    // MARK: - UI

    func ko_setupInitialUI() {
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = .black

        let config = KoWebConfiguration.ko_config()
        if let injector = ko_scriptInjector {
            config.userContentController = injector.ko_createUserContentController(self)
        }
        ko_webView = KoWebView(frame: .zero, configuration: config)
        ko_webView.backgroundColor = .clear
        ko_webView.layer.shouldRasterize = false
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        if #available(iOS 13.0, *) {
            ko_webView.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        }
        ko_webView.scrollView.contentInsetAdjustmentBehavior = .never
        ko_webView.scrollView.showsVerticalScrollIndicator = false
        ko_webView.scrollView.showsHorizontalScrollIndicator = false
        ko_webView.scrollView.bounces = false
        ko_webView.scrollView.alwaysBounceVertical = false
        ko_webView.scrollView.panGestureRecognizer.cancelsTouchesInView = false
        ko_webView.scrollView.delaysContentTouches = false
        ko_webView.scrollView.isScrollEnabled = false
        ko_webView.scrollView.keyboardDismissMode = .none
        ko_webView.scrollView.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
        ko_webView.allowsLinkPreview = false
        ko_webView.allowsBackForwardNavigationGestures = false

        if let injector = ko_scriptInjector {
            ko_webView.load(URLRequest(url: injector.ko_getInitialURL()))
        }
        view.addSubview(ko_webView)
        constrain(ko_webView) { v in
            v.edges == v.superview!.edges
        }

        let startupName = KoApp.default.ko_bStartupBgName
        ko_launchView = UIImageView(image: ko_imageWithName(name: startupName))
        ko_launchView!.contentMode = .scaleAspectFill
        ko_launchView!.frame = UIScreen.main.bounds
        view.addSubview(ko_launchView!)

        ko_progressView = KoProgressView(frame: .zero)
        ko_progressView?.backgroundColor = .clear
        view.addSubview(ko_progressView!)
        constrain(ko_progressView!, view) { progress, parent in
            progress.bottom == parent.safeAreaLayoutGuide.bottom - 60
            progress.height == 30
            progress.leading == parent.leading + 40
            progress.trailing == parent.trailing - 40
        }

        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)

        ko_edgePanGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        ko_edgePanGesture!.edges = .left
        ko_edgePanGesture!.isEnabled = false
        ko_webView.addGestureRecognizer(ko_edgePanGesture!)
    }

    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        if recognizer.state == .ended {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
    }

    // MARK: - KVO

    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey: Any]?, context: UnsafeMutableRawPointer?) {
        if keyPath == "estimatedProgress" {
            ko_progressView?.ko_setProgress(progress: max(0, ko_webView.estimatedProgress - 0.05), animated: true)
        } else if keyPath == "contentOffset" {
            guard ko_webView.scrollView.contentOffset.y != 0, !ko_isRestoringOffset else { return }
            ko_isRestoringOffset = true
            ko_webView.scrollView.setContentOffset(.zero, animated: false)
            ko_isRestoringOffset = false
        }
    }

    // MARK: - JS Evaluation

    func ko_evaluateJavaScript(_ script: String, completion: (() -> Void)?) {
        let selector = NSSelectorFromString("evaluateJavaScript:completionHandler:")
        if ko_webView.responds(to: selector), let imp = ko_webView.method(for: selector) {
            typealias FuncType = @convention(c) (AnyObject, Selector, String, @escaping (Any?, Error?) -> Void) -> Void
            let function = unsafeBitCast(imp, to: FuncType.self)
            function(ko_webView, selector, script) { _, _ in
                completion?()
            }
        }
    }

    // MARK: - Edge Pan

    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        if enable {
            ko_edgePanGesture?.edges = type ? .left : .right
            ko_edgePanGesture?.isEnabled = true
        } else {
            ko_edgePanGesture?.isEnabled = false
        }
    }

    // MARK: - KoBridgeHostProtocol

    func ko_didMoveToMainPage() {
        ko_progressView?.ko_setProgress(progress: 1)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self, let launch = self.ko_launchView, self.ko_launchView?.superview != nil else { return }
            UIView.transition(
                from: launch,
                to: self.ko_webView,
                duration: 0.1,
                options: [.transitionCrossDissolve, .curveEaseInOut]
            ) { _ in
                self.ko_launchView?.removeFromSuperview()
                self.ko_progressView?.removeFromSuperview()
                self.ko_launchView = nil
                self.ko_progressView = nil
            }
        }
        ko_didMoveToMain = true
        ko_didFinishLoad = true
        ko_deliverAfConversionIfNeeded()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            guard let self = self else { return }
            if let js = self.ko_jsWhenMoveToMain {
                self.ko_jsWhenMoveToMain = nil
                self.ko_evaluateJavaScript(js, completion: nil)
            }
        }
        KoRemotePushMiddleware.ko_shared.ko_evaluateJs = { [weak self] js in
            self?.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushMiddleware.ko_shared.ko_onLocalPush = { [weak self] userInfo in
            guard let self = self else { return }
            self.ko_shellEmitNativeAction(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        KoRemotePushMiddleware.ko_shared.ko_onWebJsReady()
    }

    func ko_presentSafari(url: URL) {
        present(SFSafariViewController(url: url), animated: true)
    }

    func ko_openExternalURL(url: URL) {
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }

    func ko_presentAppSettings() {
        if let url = URL(string: UIApplication.openSettingsURLString) {
            UIApplication.shared.open(url)
        }
    }

    func ko_presentAppStoreReview() {
        if #available(iOS 14.0, *) {
            if let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene {
                SKStoreReviewController.requestReview(in: scene)
            }
        } else {
            let id = KoApp.default.ko_appId
            if let url = URL(string: String(format: "https://apps.apple.com/app/id%@?action=write-review", id)) {
                UIApplication.shared.open(url, options: [:], completionHandler: nil)
            }
        }
    }

    func ko_presentSimpleAlert(message: String) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        present(alert, animated: true)
    }

    func ko_presentNetworkSettingsAlert() {
        let alert = UIAlertController(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(settingsURL)
            }
        })
        present(alert, animated: true)
    }

    func ko_navigateInternalWeb(data: [String: String]) {
        guard let rootVC = UIApplication.shared.delegate?.window??.rootViewController as? UINavigationController else { return }
        let factory = KoViewControllerFactory(store: ko_store)
        let url = data["url"] != nil ? URL(string: data["url"]!) : nil
        let showNavBar = data["show"] == "1"
        let vc = factory.ko_makeSimpleWebViewController(url: url, showNavBar: showNavBar)
        vc.title = data["title"] ?? ""
        rootVC.pushViewController(vc, animated: true)
    }

    func ko_switchToLoginScreen() {
        KoApp.default.ko_token = ""
        KoApp.default.ko_user = nil
        KoApp.default.ko_userId = ""
        KoApp.default.ko_isNewUser = false
        KoStorageAdapter.ko_shared.ko_remove(forKey: "user_info")
        KoStorageAdapter.ko_shared.ko_remove(forKey: "token")
        KoRemotePushMiddleware.ko_shared.ko_finish(nil)
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
            appDelegate.changeRootViewController()
        }
    }

    func ko_startIapPurchase(parameters: [String: String], completion: @escaping (String, Any?) -> Void) {
        ko_store.ko_dispatch(.iap(.createOrder(parameters: parameters, completion: completion)))
    }

    func ko_configureIapLogSink(handler: @escaping (String) -> Void) {
        ko_store.ko_dispatch(.iap(.configureLogSink(handler: handler)))
    }

    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound, .badge]) { granted, error in
            guard granted else {
                DispatchQueue.main.async { completion(false, error?.localizedDescription) }
                return
            }
            let notifContent = UNMutableNotificationContent()
            notifContent.title = title
            notifContent.body = content
            notifContent.sound = .default
            notifContent.userInfo = ["payload": payload]
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
            let request = UNNotificationRequest(identifier: "local_\(Date().timeIntervalSince1970)", content: notifContent, trigger: trigger)
            center.add(request) { error in
                DispatchQueue.main.async { completion(error == nil, error?.localizedDescription) }
            }
        }
    }

    func ko_shareToNotes(text: String, actionId: String) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { activityType, completed, _, error in
                var code = 0
                var extra: [String: Any]?
                if completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension" {
                    code = 1
                } else if let error = error {
                    extra = ["error": error.localizedDescription]
                }
                self.ko_shellEmitNativeAction(action: "shareToNotes", code: code, actionId: actionId, extraData: extra)
            }
            if let topVC = self.ko_shellKeyWindowRootViewController() {
                topVC.present(activityVC, animated: true, completion: nil)
            }
        }
    }

    func ko_saveQrImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        guard let filter = CIFilter(name: "CIQRCodeGenerator", parameters: [
            "inputMessage": Data(qrUrl.utf8),
            "inputCorrectionLevel": "M"
        ]) else {
            completion(false, "Failed to create QR code filter")
            return
        }
        guard let outputImage = filter.outputImage else {
            completion(false, "Failed to generate QR code")
            return
        }

        let scaleX = width / outputImage.extent.size.width
        let scaleY = width / outputImage.extent.size.height
        let qrImage = UIImage(ciImage: outputImage.transformed(by: CGAffineTransform(scaleX: scaleX, y: scaleY)))

        let margin: CGFloat = width * 0.3
        let textHeight: CGFloat = 50
        let totalHeight = width + textHeight + margin * 3
        let size = CGSize(width: width + margin * 2, height: totalHeight)

        let renderer = UIGraphicsImageRenderer(size: size)
        let composedImage = renderer.image { ctx in
            UIColor.white.setFill()
            ctx.fill(CGRect(origin: .zero, size: size))
            qrImage.draw(in: CGRect(x: margin, y: margin, width: width, height: width))
            let paragraph = NSMutableParagraphStyle()
            paragraph.alignment = .center
            let attrs: [NSAttributedString.Key: Any] = [
                .font: UIFont.boldSystemFont(ofSize: 30),
                .foregroundColor: UIColor.black,
                .paragraphStyle: paragraph
            ]
            let textRect = CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight)
            (text as NSString).draw(in: textRect, withAttributes: attrs)
        }

        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""

        PHPhotoLibrary.requestAuthorization { status in
            var authorized = false
            if #available(iOS 14, *) {
                authorized = (status == .authorized || status == .limited)
            } else {
                authorized = (status == .authorized)
            }
            guard authorized else {
                DispatchQueue.main.async { completion(false, "Album access denied") }
                return
            }

            var album: PHAssetCollection?
            let collections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
            collections.enumerateObjects { collection, _, stop in
                if collection.localizedTitle == albumName {
                    album = collection
                    stop.pointee = true
                }
            }
            if album == nil {
                var placeholder: PHObjectPlaceholder?
                do {
                    try PHPhotoLibrary.shared().performChangesAndWait {
                        let createRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumName)
                        placeholder = createRequest.placeholderForCreatedAssetCollection
                    }
                } catch {}
                if let placeholder = placeholder {
                    album = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [placeholder.localIdentifier], options: nil).firstObject
                }
            }

            PHPhotoLibrary.shared().performChanges({
                let creationRequest = PHAssetChangeRequest.creationRequestForAsset(from: composedImage)
                if let album = album,
                   let albumChangeRequest = PHAssetCollectionChangeRequest(for: album),
                   let assetPlaceholder = creationRequest.placeholderForCreatedAsset {
                    albumChangeRequest.addAssets([assetPlaceholder] as NSArray)
                }
            }) { success, error in
                DispatchQueue.main.async {
                    if let error = error {
                        completion(false, error.localizedDescription)
                    } else {
                        completion(success, nil)
                    }
                }
            }
        }
    }

    func ko_runSilenceReLogin(completion: @escaping ([String: Any]) -> Void) {
        ko_store.ko_dispatch(.auth(.manualLogin(inviteCode: nil, completion: completion)))
    }

    func ko_trackCreateOrder() {
        ko_store.ko_dispatch(.analytics(.trackCreateOrder))
    }

    func ko_logPurchase(data: [String: Any]) {
        ko_store.ko_dispatch(.analytics(.logPurchase(data: data)))
    }

    func ko_applyLanguageCode(_ code: String) {
        KoStorageAdapter.ko_shared.ko_saveString(code, forKey: "AppLanguageCode")
    }

    func ko_clearUserSessionForToC() {
        KoStorageAdapter.ko_shared.ko_saveBool(true, forKey: "toC")
        KoApp.default.ko_token = ""
        KoApp.default.ko_user = nil
        KoStorageAdapter.ko_shared.ko_remove(forKey: "user_info")
        KoStorageAdapter.ko_shared.ko_remove(forKey: "token")
        KoRemotePushMiddleware.ko_shared.ko_finish(nil)
    }

    // MARK: - Notification Observers

    private func ko_startNotificationObservers() {
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(ko_notifyScreenshotTaken), name: UIApplication.userDidTakeScreenshotNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_notifyScreenRecordingChanged), name: UIScreen.capturedDidChangeNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleAppBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleAppEnterBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleKeyboardNotification(_:)), name: UIResponder.keyboardWillChangeFrameNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_onBindInviteCode(_:)), name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil)
    }

    @objc private func ko_onBindInviteCode(_ n: Notification) {
        if let info = n.userInfo as? [String: Any] {
            ko_shellHandleBindMap(info)
        }
    }

    @objc private func ko_handleAppBecomeActive() {
        UIApplication.shared.isIdleTimerDisabled = true
        if let injector = ko_scriptInjector {
            let jsScript = injector.ko_buildAppLifecycleScript(state: "resumed")
            ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }

    @objc private func ko_handleAppEnterBackground() {
        if let injector = ko_scriptInjector {
            let jsScript = injector.ko_buildAppLifecycleScript(state: "paused")
            ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }

    @objc private func ko_notifyScreenshotTaken() {
        if let injector = ko_scriptInjector {
            let jsScript = injector.ko_buildScreenshotScript()
            ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }

    @objc private func ko_notifyScreenRecordingChanged() {
        let isRecording = UIScreen.main.isCaptured
        if let injector = ko_scriptInjector {
            let jsScript = injector.ko_buildScreenRecordingScript(isRecording: isRecording)
            ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }

    @objc private func ko_handleKeyboardNotification(_ notification: Notification) {
        guard
            let userInfo = notification.userInfo,
            let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
            let window = UIApplication.shared.windows.first,
            let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return }

        let height = window.frame.height - endFrame.origin.y
        ko_webView.scrollView.setContentOffset(.zero, animated: false)

        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + (height == 0 ? 0.1 : 0)) { [weak self] in
            guard let self = self, let injector = self.ko_scriptInjector else { return }
            let jsScript = injector.ko_buildKeyboardInsetScript(height: height, duration: height == 0 ? 0 : duration)
            self.ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }

    // MARK: - Bind Map

    func ko_shellHandleBindMap(_ info: [String: Any]) {
        if let js = ko_scriptInjector?.ko_handleBind(info) {
            if ko_didMoveToMain {
                ko_evaluateJavaScript(js, completion: nil)
            } else {
                ko_jsWhenMoveToMain = js
            }
        }
    }

    // MARK: - JS Script Builders

    func ko_shellEmitNativeAction(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        guard let jsString = ko_scriptInjector?.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else { return }
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
    }

    func ko_shellKeyWindowRootViewController() -> UIViewController? {
        if #available(iOS 13.0, *) {
            if let sceneRoot = UIApplication.shared.connectedScenes
                .compactMap({ $0 as? UIWindowScene })
                .flatMap({ $0.windows })
                .first(where: { $0.isKeyWindow })?.rootViewController {
                return sceneRoot
            }
        }
        return UIApplication.shared.keyWindow?.rootViewController
    }

    private func ko_buildIapLogScript(json: String) -> String {
        return ko_scriptInjector?.ko_buildIapLogScript(json: json) ?? ""
    }

    // MARK: - AF Conversion

    private func ko_prepareConversion() {
        if KoApp.default.ko_afConversion == nil {
            KoApp.default.ko_onAfConversion = { [weak self] in
                guard let self = self else { return }
                self.ko_afConversionCheck = true
                self.ko_deliverAfConversionIfNeeded()
            }
        }
    }

    private func ko_deliverAfConversionIfNeeded() {
        guard ko_afConversionCheck, ko_didFinishLoad else { return }
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil

        if let dict = KoApp.default.ko_afConversion,
           let data = KoJSONAdapter.ko_toData(dict),
           let jsonString = String(data: data, encoding: .utf8) {
            var jsStr = "afConversion('"
            jsStr += jsonString
            jsStr += "');"
            DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 5) { [weak self] in
                self?.ko_evaluateJavaScript(jsStr, completion: nil)
            }
        }
    }

    // MARK: - Utility

    private func ko_imageWithName(name: String) -> UIImage? {
        guard let path = Bundle.main.path(forResource: name, ofType: nil),
              let data = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe),
              data.count > 2 else {
            return nil
        }

        let bytes = [UInt8](data)
        let length = bytes.count

        if length >= 8 {
            let pngHeader: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
            let isPNG = Array(bytes.prefix(8)) == pngHeader
            let isJPG = bytes[0] == 0xFF && bytes[1] == 0xD8
            if isPNG || isJPG {
                return UIImage(data: data)
            }
        }

        let key = bytes[0]
        let encBytes = bytes[1...]
        let decrypted = Data(encBytes.map { $0 ^ key })
        return UIImage(data: decrypted)
    }
}

// MARK: - WKScriptMessageHandler

extension KoWebViewController: WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            let context = KoBridgeContext()
            context.ko_host = self
            context.ko_evaluateJS = { [weak self] script in
                self?.ko_evaluateJavaScript(script, completion: nil)
            }
            context.ko_emitNativeAction = { [weak self] action, code, actionId, extra in
                self?.ko_shellEmitNativeAction(action: action, code: code, actionId: actionId, extraData: extra)
            }
            context.ko_buildIapLogScript = { [weak self] json in
                return self?.ko_buildIapLogScript(json: json) ?? ""
            }
            context.ko_handleLoginResponse = { [weak self] data in
                guard let self = self, let injector = self.ko_scriptInjector else {
                    return (false, nil, nil)
                }
                return injector.ko_handleLoginResponse(data: data)
            }
            context.ko_isNetworkAvailable = { completion in
                let monitor = NWPathMonitor()
                let queue = DispatchQueue(label: "")
                monitor.pathUpdateHandler = { path in
                    DispatchQueue.main.async {
                        completion(path.status == .satisfied)
                    }
                    monitor.cancel()
                }
                monitor.start(queue: queue)
            }
            self.ko_bridgeChain?.ko_handleMessage(name: message.name, body: message.body, context: context)
        }
    }
}

// MARK: - WKNavigationDelegate + WKUIDelegate

extension KoWebViewController: WKNavigationDelegate, WKUIDelegate {
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }

    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }

    @available(iOS 15.0, *)
    public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }

    public func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        let factory = KoViewControllerFactory(store: ko_store)
        factory.ko_methonSwitchToWebView(bindMap: nil)
    }
}
