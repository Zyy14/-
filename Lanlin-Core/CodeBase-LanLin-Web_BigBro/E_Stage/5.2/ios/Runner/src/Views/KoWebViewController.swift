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

        let webView = ko_buildWebViewInstance()
        ko_webView = webView

        view.addSubview(webView)
        constrain(webView) { v in
            v.edges == v.superview!.edges
        }

        let startupName = KoApp.default.ko_bStartupBgName
        let launch = UIImageView(image: ko_imageWithName(name: startupName))
        launch.contentMode = .scaleAspectFill
        launch.frame = UIScreen.main.bounds
        view.addSubview(launch)

        let progress = KoProgressView(frame: .zero)
        progress.backgroundColor = .clear
        view.addSubview(progress)
        constrain(progress, view) { p, parent in
            p.bottom == parent.safeAreaLayoutGuide.bottom - 60
            p.height == 30
            p.leading == parent.leading + 40
            p.trailing == parent.trailing - 40
        }

        let gesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        gesture.edges = .left
        gesture.isEnabled = false
        webView.addGestureRecognizer(gesture)

        webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)

        ko_launchView = launch
        ko_progressView = progress
        ko_edgePanGesture = gesture

        if let injector = ko_scriptInjector {
            webView.load(URLRequest(url: injector.ko_getInitialURL()))
        }
    }

    /// Builds a fully configured KoWebView instance with scroll view settings
    private func ko_buildWebViewInstance() -> KoWebView {
        let config = KoWebConfiguration.ko_config()
        if let injector = ko_scriptInjector {
            config.userContentController = injector.ko_createUserContentController(self)
        }
        let webView = KoWebView(frame: .zero, configuration: config)
        webView.backgroundColor = .clear
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        if #available(iOS 13.0, *) {
            webView.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        }
        let scroll = webView.scrollView
        scroll.contentInsetAdjustmentBehavior = .never
        scroll.showsVerticalScrollIndicator = false
        scroll.showsHorizontalScrollIndicator = false
        scroll.bounces = false
        scroll.alwaysBounceVertical = false
        scroll.panGestureRecognizer.cancelsTouchesInView = false
        scroll.delaysContentTouches = false
        scroll.isScrollEnabled = false
        scroll.keyboardDismissMode = .none
        scroll.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
        webView.allowsLinkPreview = false
        webView.allowsBackForwardNavigationGestures = false
        return webView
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
        ko_webView.evaluateJavaScript(script) { _, _ in
            completion?()
        }
    }

    // MARK: - Edge Pan

    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        ko_edgePanGesture?.isEnabled = enable
        guard enable else { return }
        ko_edgePanGesture?.edges = type ? .left : .right
    }

    // MARK: - KoBridgeHostProtocol

    func ko_didMoveToMainPage() {
        ko_didMoveToMain = true
        ko_didFinishLoad = true
        ko_transitionFromLaunch()
        ko_deliverAfConversionIfNeeded()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            guard let self = self else { return }
            guard let js = self.ko_jsWhenMoveToMain else { return }
            self.ko_jsWhenMoveToMain = nil
            self.ko_evaluateJavaScript(js, completion: nil)
        }
        ko_bindPushMiddleware()
    }

    /// Handles the launch-to-web cross-dissolve transition animation
    private func ko_transitionFromLaunch() {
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
    }

    /// Binds push middleware JS evaluation and local push callbacks
    private func ko_bindPushMiddleware() {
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
        guard #available(iOS 14.0, *) else {
            let id = KoApp.default.ko_appId
            if let url = URL(string: String(format: "https://apps.apple.com/app/id%@?action=write-review", id)) {
                UIApplication.shared.open(url, options: [:], completionHandler: nil)
            }
            return
        }
        guard let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene else { return }
        SKStoreReviewController.requestReview(in: scene)
    }

    func ko_presentSimpleAlert(message: String) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        present(alert, animated: true)
    }

    func ko_presentNetworkSettingsAlert() {
        let cancelAction = UIAlertAction(title: "Cancel".ko_localized, style: .cancel)
        let settingsAction = UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            guard let settingsURL = URL(string: UIApplication.openSettingsURLString) else { return }
            UIApplication.shared.open(settingsURL)
        }
        let alert = UIAlertController(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            preferredStyle: .alert
        )
        [cancelAction, settingsAction].forEach { alert.addAction($0) }
        present(alert, animated: true)
    }

    func ko_navigateInternalWeb(data: [String: String]) {
        guard let rootVC = UIApplication.shared.delegate?.window??.rootViewController as? UINavigationController else { return }
        let urlString = data["url"]
        let targetURL = urlString.flatMap { URL(string: $0) }
        let shouldShowNav = data["show"].map { $0 == "1" } ?? false
        let factory = KoViewControllerFactory(store: ko_store)
        let vc = factory.ko_makeSimpleWebViewController(url: targetURL, showNavBar: shouldShowNav)
        vc.title = data["title"] ?? ""
        rootVC.pushViewController(vc, animated: true)
    }

    func ko_switchToLoginScreen() {
        ko_purgeUserSession()
        KoApp.default.ko_userId = ""
        KoApp.default.ko_isNewUser = false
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
        let nc = UNUserNotificationCenter.current()
        nc.requestAuthorization(options: [.alert, .sound, .badge]) { granted, authError in
            guard granted else {
                DispatchQueue.main.async { completion(false, authError?.localizedDescription) }
                return
            }
            let body = UNMutableNotificationContent()
            body.title = title
            body.body = content
            body.sound = .default
            body.userInfo = ["payload": payload]
            let req = UNNotificationRequest(
                identifier: "local_" + String(Date().timeIntervalSince1970),
                content: body,
                trigger: UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
            )
            nc.add(req) { scheduleError in
                DispatchQueue.main.async { completion(scheduleError == nil, scheduleError?.localizedDescription) }
            }
        }
    }

    func ko_shareToNotes(text: String, actionId: String) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            guard let topVC = self.ko_shellKeyWindowRootViewController() else { return }
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { activityType, completed, _, error in
                let notesTarget = "com.apple.mobilenotes.SharingExtension"
                let isNotesSuccess = completed && activityType?.rawValue == notesTarget
                let resultCode = isNotesSuccess ? 1 : 0
                var extraPayload: [String: Any]?
                if !isNotesSuccess, let err = error {
                    extraPayload = ["error": err.localizedDescription]
                }
                self.ko_shellEmitNativeAction(action: "shareToNotes", code: resultCode, actionId: actionId, extraData: extraPayload)
            }
            topVC.present(activityVC, animated: true, completion: nil)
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

        let spec: [String: Any] = ["width": width, "text": text, "ciImage": outputImage]
        guard let composedImage = ko_generateQrPosterImage(spec: spec) else {
            completion(false, "Failed to generate QR code")
            return
        }
        ko_writeImageToCustomAlbum(image: composedImage, completion: completion)
    }

    /// Generates a composed QR poster image from CIImage, width and text
    private func ko_generateQrPosterImage(spec: [String: Any]) -> UIImage? {
        guard let width = spec["width"] as? CGFloat,
              let text = spec["text"] as? String,
              let outputImage = spec["ciImage"] as? CIImage else { return nil }

        let scale = width / outputImage.extent.size.width
        let qrImage = UIImage(ciImage: outputImage.transformed(by: CGAffineTransform(scaleX: scale, y: scale)))

        let margin = width * 0.3
        let textHeight: CGFloat = 50
        let totalHeight = width + textHeight + margin * 3
        let canvasSize = CGSize(width: width + margin * 2, height: totalHeight)

        let renderer = UIGraphicsImageRenderer(size: canvasSize)
        return renderer.image { ctx in
            UIColor.white.setFill()
            ctx.fill(CGRect(origin: .zero, size: canvasSize))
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
    }

    /// Saves an image to a custom album named after the app
    private func ko_writeImageToCustomAlbum(image: UIImage, completion: @escaping (Bool, String?) -> Void) {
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
                let creationRequest = PHAssetChangeRequest.creationRequestForAsset(from: image)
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
        ko_purgeUserSession()
    }

    /// Clears common user session data shared between logout flows
    private func ko_purgeUserSession() {
        KoApp.default.ko_token = ""
        KoApp.default.ko_user = nil
        KoStorageAdapter.ko_shared.ko_remove(forKey: "user_info")
        KoStorageAdapter.ko_shared.ko_remove(forKey: "token")
        KoRemotePushMiddleware.ko_shared.ko_finish(nil)
    }

    // MARK: - Notification Observers

    private func ko_startNotificationObservers() {
        let nc = NotificationCenter.default
        nc.addObserver(self, selector: #selector(ko_handleAppBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        nc.addObserver(self, selector: #selector(ko_handleAppEnterBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        nc.addObserver(self, selector: #selector(ko_handleKeyboardNotification(_:)), name: UIResponder.keyboardWillChangeFrameNotification, object: nil)
        nc.addObserver(self, selector: #selector(ko_notifyScreenshotTaken), name: UIApplication.userDidTakeScreenshotNotification, object: nil)
        nc.addObserver(self, selector: #selector(ko_notifyScreenRecordingChanged), name: UIScreen.capturedDidChangeNotification, object: nil)
        nc.addObserver(self, selector: #selector(ko_onBindInviteCode(_:)), name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil)
    }

    @objc private func ko_onBindInviteCode(_ n: Notification) {
        guard let info = n.userInfo as? [String: Any] else { return }
        ko_shellHandleBindMap(info)
    }

    @objc private func ko_handleAppBecomeActive() {
        UIApplication.shared.isIdleTimerDisabled = true
        ko_relayLifecycleState(state: "resumed")
    }

    @objc private func ko_handleAppEnterBackground() {
        ko_relayLifecycleState(state: "paused")
    }

    /// Relays app lifecycle state changes to the web layer via injector
    private func ko_relayLifecycleState(state: String) {
        guard let injector = ko_scriptInjector else { return }
        ko_evaluateJavaScript(injector.ko_buildAppLifecycleScript(state: state), completion: nil)
    }

    @objc private func ko_notifyScreenshotTaken() {
        guard let injector = ko_scriptInjector else { return }
        ko_evaluateJavaScript(injector.ko_buildScreenshotScript(), completion: nil)
    }

    @objc private func ko_notifyScreenRecordingChanged() {
        guard let injector = ko_scriptInjector else { return }
        ko_evaluateJavaScript(injector.ko_buildScreenRecordingScript(isRecording: UIScreen.main.isCaptured), completion: nil)
    }

    @objc private func ko_handleKeyboardNotification(_ notification: Notification) {
        guard let payload = notification.userInfo else { return }
        guard let endFrame = payload[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return }
        guard let animDuration = payload[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double else { return }
        guard let windowHeight = UIApplication.shared.windows.first?.frame.height else { return }

        let kbHeight = windowHeight - endFrame.origin.y
        ko_webView.scrollView.setContentOffset(.zero, animated: false)

        let delay = kbHeight == 0 ? 0.1 : 0.0
        let effectiveDuration = kbHeight == 0 ? 0.0 : animDuration
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self = self, let injector = self.ko_scriptInjector else { return }
            self.ko_evaluateJavaScript(injector.ko_buildKeyboardInsetScript(height: kbHeight, duration: effectiveDuration), completion: nil)
        }
    }

    // MARK: - Bind Map

    func ko_shellHandleBindMap(_ info: [String: Any]) {
        guard let js = ko_scriptInjector?.ko_handleBind(info) else { return }
        guard ko_didMoveToMain else {
            ko_jsWhenMoveToMain = js
            return
        }
        ko_evaluateJavaScript(js, completion: nil)
    }

    // MARK: - JS Script Builders

    func ko_shellEmitNativeAction(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        guard let jsString = ko_scriptInjector?.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else { return }
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
    }

    func ko_shellKeyWindowRootViewController() -> UIViewController? {
        var result: UIViewController?
        if #available(iOS 13.0, *) {
            result = UIApplication.shared.connectedScenes
                .compactMap { $0 as? UIWindowScene }
                .flatMap { $0.windows }
                .first { $0.isKeyWindow }?
                .rootViewController
        }
        return result ?? UIApplication.shared.keyWindow?.rootViewController
    }

    private func ko_buildIapLogScript(json: String) -> String {
        return ko_scriptInjector?.ko_buildIapLogScript(json: json) ?? ""
    }

    // MARK: - AF Conversion

    private func ko_prepareConversion() {
        guard KoApp.default.ko_afConversion == nil else { return }
        KoApp.default.ko_onAfConversion = { [weak self] in
            guard let self = self else { return }
            self.ko_afConversionCheck = true
            self.ko_deliverAfConversionIfNeeded()
        }
    }

    private func ko_deliverAfConversionIfNeeded() {
        guard ko_afConversionCheck, ko_didFinishLoad else { return }
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil

        guard let dict = KoApp.default.ko_afConversion else { return }
        guard let data = KoJSONAdapter.ko_toData(dict) else { return }
        guard let jsonString = String(data: data, encoding: .utf8) else { return }
        var jsStr = "afConversion('"
        jsStr += jsonString
        jsStr += "');"
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) { [weak self] in
            self?.ko_evaluateJavaScript(jsStr, completion: nil)
        }
    }

    // MARK: - Utility

    private func ko_imageWithName(name: String) -> UIImage? {
        guard let path = Bundle.main.path(forResource: name, ofType: nil) else { return nil }
        guard let data = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe) else { return nil }
        guard data.count > 2 else { return nil }

        let raw = [UInt8](data)

        if raw.count >= 8 {
            if raw[0] == 0xFF && raw[1] == 0xD8 {
                return UIImage(data: data)
            }
            if Array(raw.prefix(8)) == [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A] {
                return UIImage(data: data)
            }
        }

        let decoded = Data(raw.dropFirst().map { $0 ^ raw[0] })
        return UIImage(data: decoded)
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
