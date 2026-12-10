//
//  KoWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/22.
//

import UIKit
@preconcurrency import WebKit
import SVProgressHUD
import SafariServices.SFSafariViewController
import StoreKit.SKStoreReviewController

class KoWebView: WKWebView {
    override var inputAccessoryView: UIView? {
        return nil
    }
}

class KoWeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    weak var delegate: WKScriptMessageHandler?
    
    init(delegate: WKScriptMessageHandler) {
        self.delegate = delegate
    }
    
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        delegate?.userContentController(userContentController, didReceive: message)
    }
}

class KoWebViewController: KoBaseViewController {
    private let ko_container = KoDependencyContainer.default
    public var ko_bindMap: [String:Any]?
    var ko_webView: KoWebView!
    
    var ko_progressView: KoProgressView?
    
    var ko_launchView: UIImageView?
    
    var ko_didMoveToMain = false
    var ko_jsWhenMoveToMain: String?
    
    fileprivate var ko_edgePanGesture: UIScreenEdgePanGestureRecognizer?
    
    fileprivate var ko_viewModel = KoWebViewModel()
    
    private var ko_scriptDispatchTable: [String: (Any) -> Void] = [:]
    private var ko_webActionDispatchTable: [String: ([String: Any], String) -> Void] = [:]
    
    override func viewDidLoad() {
        super.viewDidLoad()
        KoApp.default.ko_inWeb = true
        
        ko_container.ko_iapService.ko_start()
        
        if let info = ko_bindMap {
            ko_handleBind(info)
        }
        
        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_setupInitialUI()
        ko_setupNotifications()
        ko_viewModel.ko_onEvaluateJS = { [weak self] script in
            self?.ko_evaluateJavaScript(script, completion: nil)
        }
        ko_viewModel.ko_prepareConversion()
        ko_buildScriptDispatchTable()
        ko_buildWebActionDispatchTable()
    }
    
    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        UIApplication.shared.isIdleTimerDisabled = true
    }
    
    deinit {
        KoApp.default.ko_inWeb = false
        NotificationCenter.default.removeObserver(self)
        ko_webView.removeObserver(self, forKeyPath: "estimatedProgress")
        ko_webView.scrollView.removeObserver(self, forKeyPath: "contentOffset")
        ko_webView.configuration.userContentController.removeAllUserScripts()
        ko_webView.removeFromSuperview()
        ko_webView.stopLoading()
    }
    
    /// 初始化用户界面和组件
    func ko_setupInitialUI() {
        UIApplication.shared.isIdleTimerDisabled = true;
        view.backgroundColor = .black
        
        ko_webView = ko_assembleWebView()
        ko_applyScrollViewPolicy(ko_webView.scrollView)
        ko_webView.load(URLRequest(url: ko_viewModel.ko_getInitialURL()))
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        
        ko_launchView = ko_assembleLaunchOverlay()
        view.addSubview(ko_launchView!)
        
        ko_progressView = ko_assembleProgressIndicator()
        view.addSubview(ko_progressView!)
        ko_progressView!.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
        
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
        
        ko_edgePanGesture = ko_assembleEdgePanRecognizer()
        ko_webView.addGestureRecognizer(ko_edgePanGesture!)
    }
    
    /// 组装主 WebView 实例
    private func ko_assembleWebView() -> KoWebView {
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
        let webView = KoWebView(frame: .zero, configuration: config)
        webView.backgroundColor = .clear
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        if #available(iOS 13.0, *) {
            webView.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        } else {
            // Fallback on earlier versions
        }
        webView.allowsLinkPreview = false
        webView.allowsBackForwardNavigationGestures = false
        return webView
    }
    
    /// 配置 ScrollView 行为策略
    private func ko_applyScrollViewPolicy(_ sv: UIScrollView) {
        sv.showsVerticalScrollIndicator = false
        sv.showsHorizontalScrollIndicator = false
        sv.bounces = false
        sv.alwaysBounceVertical = false
        sv.delaysContentTouches = false
        sv.isScrollEnabled = false
        sv.contentInsetAdjustmentBehavior = .never
        sv.panGestureRecognizer.cancelsTouchesInView = false
        sv.keyboardDismissMode = .none
        sv.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
    }
    
    /// 组装启动遮罩图
    private func ko_assembleLaunchOverlay() -> UIImageView {
        let imageView = UIImageView(image: ko_viewModel.ko_imageWithName(name: KoApp.default.ko_bStartupBgName))
        imageView.contentMode = .scaleAspectFill
        imageView.frame = UIScreen.main.bounds
        return imageView
    }
    
    /// 组装进度指示器
    private func ko_assembleProgressIndicator() -> KoProgressView {
        let pv = KoProgressView(frame: .zero)
        pv.backgroundColor = .clear
        return pv
    }
    
    /// 组装边缘滑动手势
    private func ko_assembleEdgePanRecognizer() -> UIScreenEdgePanGestureRecognizer {
        let gesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        gesture.edges = .left
        gesture.isEnabled = false
        return gesture
    }
    
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        if recognizer.state == .ended {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        let targetEdge: UIRectEdge = type ? .left : .right
        ko_edgePanGesture?.edges = enable ? targetEdge : (ko_edgePanGesture?.edges ?? .left)
        ko_edgePanGesture?.isEnabled = enable
    }
    
    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        if keyPath == "estimatedProgress" {
            ko_progressView?.ko_setProgress(progress:max(0, ko_webView.estimatedProgress - 0.05), animated: true)
        } else if keyPath == "contentOffset" {
            guard ko_webView.scrollView.contentOffset.y != 0, !ko_viewModel.ko_isRestoringOffset else {
                return
            }
            ko_viewModel.ko_isRestoringOffset = true
            ko_webView.scrollView.setContentOffset(.zero, animated: false)
            ko_viewModel.ko_isRestoringOffset = false
        }
    }
    
    /// 执行JavaScript脚本
    func ko_evaluateJavaScript(_ script: String, completion: ( () -> Void)?) {
        let selectorString = "evaluateJavaScript:completionHandler:"
        let selector = NSSelectorFromString(selectorString)
        if ko_webView.responds(to: selector), let imp = ko_webView.method(for: selector) {
            typealias FuncType = @convention(c) (AnyObject, Selector, String, @escaping (Any?, Error?) -> Void) -> Void
            let function = unsafeBitCast(imp, to: FuncType.self)
            function(ko_webView, selector, script) { result, error in
                if let c = completion {
                    c()
                }
            }
        }
    }
}

extension KoWebViewController {
    /// 设置系统通知监听
    fileprivate func ko_setupNotifications() {
        let registrations: [(Selector, Notification.Name)] = [
            (#selector(ko_notifyScreenshotTaken), UIApplication.userDidTakeScreenshotNotification),
            (#selector(ko_notifyScreenRecordingChanged), UIScreen.capturedDidChangeNotification),
            (#selector(ko_handleAppBecomeActive), UIApplication.didBecomeActiveNotification),
            (#selector(ko_handleAppEnterBackground), UIApplication.didEnterBackgroundNotification),
            (#selector(ko_handleKeyboardNotification(_:)), UIResponder.keyboardWillChangeFrameNotification),
            (#selector(ko_onBindInviteCode(_:)), Notification.Name(rawValue: "BindInviteCodeNotification")),
        ]
        registrations.forEach { pair in
            NotificationCenter.default.addObserver(self, selector: pair.0, name: pair.1, object: nil)
        }
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        if let info = n.userInfo as? Dictionary<String, Any> {
            ko_handleBind(info)
        }
    }
    
    func ko_handleBind(_ info: [String: Any]) {
        if let js = ko_viewModel.ko_handleBind(info) {
            if ko_didMoveToMain {
                ko_evaluateJavaScript(js, completion: nil)
            } else {
                ko_jsWhenMoveToMain = js
            }
        }
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        UIApplication.shared.isIdleTimerDisabled = true
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: "resumed")
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: "paused")
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        let jsScript = ko_viewModel.ko_buildScreenshotScript()
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        let isRecording = UIScreen.main.isCaptured
        let jsScript = ko_viewModel.ko_buildScreenRecordingScript(isRecording: isRecording)
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        guard
            let userInfo = notification.userInfo,
            let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
            let window = UIApplication.shared.windows.first,
            let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return }
        
        let height = window.frame.height - endFrame.origin.y
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + (height == 0 ? 0.1 : 0)) { [weak self] in
            guard let self = self else { return }
            
            let jsScript = self.ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: height == 0 ? 0 : duration)
            self.ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }
}

extension KoWebViewController: WKNavigationDelegate, WKUIDelegate {
    
    public func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ko_progressView?.ko_setProgress(progress: 0.95)
        ko_viewModel.ko_didFinishLoad = true
        ko_viewModel.ko_deliverAfConversionIfNeeded()
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    @available(iOS 15.0, *) public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }
    
    public func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
            let web = KoWebViewController()
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: web)
            appDelegate.window?.makeKeyAndVisible()
        }
    }
}

extension KoWebViewController {
    /// 导航到简单WebView页面
    func ko_navigateToSimpleWeb(data: [String: String]) {
        let nav = ko_resolveRootNavigation()
        guard nav != nil else { return }
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"].flatMap { URL(string: $0) }
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        nav?.pushViewController(vc, animated: true)
    }
    
    /// 获取根导航控制器
    private func ko_resolveRootNavigation() -> UINavigationController? {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
        return appDelegate.window?.rootViewController as? UINavigationController
    }
    
    /// 展示Safari浏览器控制器
    func ko_presentSafariViewController(with url: URL) {
        present(SFSafariViewController(url: url), animated: true)
    }
    
    /// 打开外部URL
    func ko_openExternalURL(_ url: URL) {
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }
    
    /// 打开应用设置页面
    func ko_presentAppSettings() {
        if let url = URL(string: UIApplication.openSettingsURLString) {
            UIApplication.shared.open(url)
        }
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        if #available(iOS 14.0, *) {
            let scene = UIApplication.shared.connectedScenes
                .compactMap { $0 as? UIWindowScene }
                .first
            guard let windowScene = scene else { return }
            SKStoreReviewController.requestReview(in: windowScene)
        } else {
            let reviewUrl = String(format: "https://apps.apple.com/app/id%@?action=write-review", KoApp.default.ko_appId)
            guard let url = URL(string: reviewUrl) else { return }
            UIApplication.shared.open(url, options: [:], completionHandler: nil)
        }
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        KoRemotePushService.ko_shared.ko_finish(nil)
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        if let appdelegate = UIApplication.shared.delegate as? AppDelegate {
            appdelegate.changeRootViewController()
        }
    }
}

extension KoWebViewController {
    
    /// 构建脚本消息分发表
    private func ko_buildScriptDispatchTable() {
        ko_scriptDispatchTable["EnableEdgePan"] = { [weak self] body in
            guard let self = self,
                  let dict = body as? [String: Any],
                  let enable = dict["enable"] as? String,
                  let isLeftEdge = dict["left"] as? String else { return }
            self.ko_updateEdgePanGesture(enable: enable == "1", type: isLeftEdge == "1")
            if enable == "1" {
                self.ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
            }
        }
        ko_scriptDispatchTable["DidMoveToMainPage"] = { [weak self] _ in
            self?.ko_processMainPageReady()
        }
        ko_scriptDispatchTable["newTppClose"] = { [weak self] _ in
            self?.ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
        ko_scriptDispatchTable["openVipService"] = { [weak self] _ in
            self?.ko_evaluateJavaScript("openVipService();", completion: nil)
        }
        ko_scriptDispatchTable["recharge"] = { [weak self] _ in
            self?.ko_evaluateJavaScript("recharge();", completion: nil)
        }
        ko_scriptDispatchTable["Logout"] = { [weak self] _ in
            self?.ko_switchToLoginScreen()
        }
        ko_scriptDispatchTable["OpenAppBrowser"] = { [weak self] body in
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                self?.ko_presentSafariViewController(with: url)
            }
        }
        ko_scriptDispatchTable["OpenLink"] = { [weak self] body in
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                self?.ko_openExternalURL(url)
            }
        }
        ko_scriptDispatchTable["LogPurchase"] = { [weak self] body in
            guard let dictionary = body as? [String: Any] else { return }
            self?.ko_viewModel.ko_logPurchase(data: dictionary)
        }
        ko_scriptDispatchTable["OpenAppStoreReview"] = { [weak self] _ in
            self?.ko_presentAppStoreReview()
        }
        ko_scriptDispatchTable["OpenAppSettings"] = { [weak self] _ in
            self?.ko_presentAppSettings()
        }
        ko_scriptDispatchTable["OpenInternalWeb"] = { [weak self] body in
            if let dictionary = body as? [String: String] {
                self?.ko_navigateToSimpleWeb(data: dictionary)
            }
        }
        ko_scriptDispatchTable["UpdateLanguage"] = { [weak self] body in
            if let lang = body as? String {
                self?.ko_container.ko_languageService.ko_setLanguageCode(lang)
            }
        }
        ko_scriptDispatchTable["CallNativeAction"] = { [weak self] body in
            guard let jsonString = body as? String,
                  let data = jsonString.data(using: .utf8),
                  let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let action = dict["action"] as? String,
                  let param = dict["param"] as? [String: Any] else { return }
            self?.ko_handleWebAction(action, param)
        }
        ko_scriptDispatchTable["OpenAppPurchase"] = { [weak self] body in
            if let dictionary = body as? [String: Any] {
                self?.ko_openInAppPurchase(data: dictionary)
            }
        }
    }
    
    /// 处理主页就绪后的一系列初始化动作
    private func ko_processMainPageReady() {
        ko_progressView?.ko_setProgress(progress: 1)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self, let launch = self.ko_launchView, self.ko_launchView?.superview != nil else {
                return
            }
            UIView.transition(
                from: launch,
                to: self.ko_webView,
                duration: 0.1,
                options: [.transitionCrossDissolve, .curveEaseInOut]) { _ in
                self.ko_launchView?.removeFromSuperview()
                self.ko_progressView?.removeFromSuperview()
                self.ko_launchView = nil
                self.ko_progressView = nil
            }
        }
        ko_didMoveToMain = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            if self == nil {
                return
            }
            if let js = self?.ko_jsWhenMoveToMain {
                self?.ko_jsWhenMoveToMain = nil
                self?.ko_evaluateJavaScript(js, completion: nil)
            }
        }
        ko_registerRemotePushHandlers()
    }
    
    /// 注册远程推送的 JS 回调和本地推送处理
    private func ko_registerRemotePushHandlers() {
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak self] js in
            guard let self = self else { return }
            self.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak self] userInfo in
            guard let self = self else { return }
            self.ko_callNativeActionResult(
                action: "clickLocalNotification",
                code: 1,
                actionId: "0",
                extraData: userInfo
            )
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
    }
    
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        if let handler = ko_scriptDispatchTable[name] {
            handler(body)
        }
    }
}

extension KoWebViewController: WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        DispatchQueue.main.async {
            self.ko_handleScriptMessage(message.name, message.body)
        }
    }
}

extension KoWebViewController {
    
    /// 构建 Web Action 分发表
    private func ko_buildWebActionDispatchTable() {
        ko_webActionDispatchTable["saveImage"] = { [weak self] param, actionId in
            guard let width = param["width"] as? CGFloat,
                  let qrUrl = param["qrUrl"] as? String,
                  let text = param["text"] as? String else { return }
            self?.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
        }
        ko_webActionDispatchTable["shareToNotes"] = { [weak self] param, actionId in
            guard let text = param["text"] as? String else { return }
            self?.ko_shareToNotes(text: text, actionId: actionId)
        }
        ko_webActionDispatchTable["sendLocalNotification"] = { [weak self] param, actionId in
            guard let self = self,
                  let title = param["title"] as? String,
                  let content = param["content"] as? String,
                  let payload = param["payload"] as? String else {
                self?.ko_callNativeActionResult(action: "sendLocalNotification", code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
                return
            }
            self.ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
        }
        ko_webActionDispatchTable["silenceLogin"] = { [weak self] param, actionId in
            var fullParam = param
            fullParam["actionId"] = actionId
            self?.ko_handleSilenceLogin("silenceLogin", fullParam)
        }
        ko_webActionDispatchTable["toCLogout"] = { _ , _ in
            UserDefaults.standard.set(true, forKey: "toC")
            KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        }
        ko_webActionDispatchTable["onPurchase"] = { [weak self] _, actionId in
            self?.ko_callNativeActionResult(action: "onPurchase", code: 1, actionId: actionId, extraData: nil)
        }
        ko_webActionDispatchTable["onCreateOrder"] = { [weak self] _, actionId in
            self?.ko_container.ko_analyticsService.ko_ajCreateOrderEvent()
            self?.ko_callNativeActionResult(action: "onCreateOrder", code: 1, actionId: actionId, extraData: nil)
        }
    }
    
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
        guard let actionId = param["actionId"] as? String else { return }
        
        if let tableHandler = ko_webActionDispatchTable[action] {
            tableHandler(param, actionId)
            return
        }
        
        if ko_handleAppSchemeCheck(action, actionId: actionId) {
            return
        }
    }
    
    /// 处理 URL Scheme 可用性检测类动作
    private func ko_handleAppSchemeCheck(_ action: String, actionId: String) -> Bool {
        let schemeMap: [String: String] = [
            "isTestFlightInstalled": "itms-beta://",
            "isWhatsAppInstalled": "whatsapp://send",
            "isTelegramInstalled": "tg://resolve",
        ]
        guard let scheme = schemeMap[action] else { return false }
        var canOpen = false
        if let url = URL(string: scheme) {
            canOpen = UIApplication.shared.canOpenURL(url)
        }
        ko_callNativeActionResult(action: action, code: canOpen ? 1 : 0, actionId: actionId, extraData: nil)
        return true
    }
    
    private func ko_showLoginMessage(_ message: String?) {
        guard let msg = message, !msg.isEmpty else { return }
        
        let alert = UIAlertController(title: nil, message: msg, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        present(alert, animated: true)
    }
    
    /// 启动应用内购买流程
    private func ko_openInAppPurchase(data: [String: Any]) {
        guard let goodsCode = data["goodsCode"] as? String else { return }
        
        ko_container.ko_orderRepository.ko_addLog = { [weak self] json in
            guard let self = self else { return }
            let jsScript = self.ko_viewModel.ko_buildIapLogScript(json: json)
            DispatchQueue.main.async {
                self.ko_evaluateJavaScript(jsScript, completion: nil)
            }
        }
        
        let param = ko_buildPurchaseParam(data, goodsCode: goodsCode)
        SVProgressHUD.show()
        ko_container.ko_iapService.ko_startPurchase(data: param) { [weak self] status, data in
            guard let self = self else { return }
            self.ko_handlePurchaseResult(status: status, data: data)
        }
    }
    
    /// 组装内购请求参数
    private func ko_buildPurchaseParam(_ data: [String: Any], goodsCode: String) -> [String: String] {
        var param: [String: String] = [:]
        param["goodsCode"] = goodsCode
        param["payChannel"] = "IAP"
        param["entry"] = (data["paySource"] as? String ?? "")
        param["source"] = (data["invitationId"] as? String ?? "")
        return param
    }
    
    /// 处理内购结果回调
    private func ko_handlePurchaseResult(status: String, data: Any?) {
        switch status {
        case "success":
            SVProgressHUD.dismiss()
            if let order = data as? [String: Any] {
                ko_callNativeActionResult(
                    action: "iapSuccess",
                    code: 1,
                    actionId: "0",
                    extraData: order
                )
            }
        case "failed":
            if let message = data as? String {
                SVProgressHUD.showInfo(withStatus: "Purchase failed: " + message)
            } else {
                SVProgressHUD.showInfo(withStatus: "Purchase failed".ko_localized)
            }
        default:
            SVProgressHUD.dismiss()
        }
    }
    
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        let result = ko_viewModel.ko_handleLoginResponse(data: data)
        let resolvedActionId = (param["actionId"] as? String) ?? ""
        
        guard result.success else {
            let failCtx: [String: Any] = ["message": result.message as Any, "action": action, "actionId": resolvedActionId]
            ko_processLoginFailure(failCtx)
            return
        }
        
        if let jsScript = result.jsScript {
            ko_evaluateJavaScript(jsScript, completion: nil)
        }
        UserDefaults.standard.removeObject(forKey: "toC")
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
            guard let self = self else { return }
            self.ko_callNativeActionResult(action: action, code: 1, actionId: resolvedActionId)
        }
    }
    
    /// 处理登录失败分支
    private func ko_processLoginFailure(_ ctx: [String: Any]) {
        let message = ctx["message"] as? String
        let action = ctx["action"] as? String ?? ""
        let actionId = ctx["actionId"] as? String ?? ""
        ko_viewModel.ko_isNetworkAvailable { [weak self] available in
            guard let self = self else { return }
            
            if available {
                let displayMsg = (message != nil && !message!.isEmpty) ? message : "No Internet Connection".ko_localized
                self.ko_showLoginMessage(displayMsg)
            } else {
                self.ko_showNetworkAlert()
            }
            
            DispatchQueue.main.async {
                self.ko_callNativeActionResult(action: action, code: 0, actionId: actionId)
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        let alert = UIAlertController(title: "No Network Connection".ko_localized,
                                      message: "No network connection. Please check your internet settings.".ko_localized,
                                      preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(settingsURL)
            }
        })
        present(alert, animated: true)
    }
    
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        KoDependencyContainer.default.ko_authService.ko_manualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data, action: action, param: param)
        }
    }
    
    // 通知发送
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { [weak self] success, error in
            guard let self = self else { return }
            
            var extra: [String: Any]?
            if let error = error {
                extra = ["error": error]
            }
            
            self.ko_callNativeActionResult(
                action: "sendLocalNotification",
                code: success ? 1 : 0,
                actionId: actionId,
                extraData: extra
            )
        }
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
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
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        DispatchQueue.main.async {
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { activityType, completed, items, error in
                let outcome = self.ko_evaluateShareOutcome(activityType: activityType, completed: completed, error: error)
                self.ko_callNativeActionResult(
                    action: "shareToNotes",
                    code: outcome["code"] as? Int ?? 0,
                    actionId: actionId,
                    extraData: outcome["extra"] as? [String: Any]
                )
            }
            if let topVC = self.ko_getKeyWindowRootViewController() {
                topVC.present(activityVC, animated: true, completion: nil)
            }
        }
    }
    
    /// 评估分享结果
    private func ko_evaluateShareOutcome(activityType: UIActivity.ActivityType?, completed: Bool, error: Error?) -> [String: Any] {
        var result: [String: Any] = ["code": 0]
        if completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension" {
            result["code"] = 1
        } else if let error = error {
            result["extra"] = ["error": error.localizedDescription] as [String: Any]
        }
        return result
    }

    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        guard let jsString = ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else {
            return
        }
        
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { [weak self] success, error in
            guard let self = self else { return }
            
            var extra: [String: Any]?
            if let error = error {
                extra = ["error": error]
            }
            
            self.ko_callNativeActionResult(
                action: "saveImage",
                code: success ? 1 : 0,
                actionId: actionId,
                extraData: extra
            )
        }
    }
}
