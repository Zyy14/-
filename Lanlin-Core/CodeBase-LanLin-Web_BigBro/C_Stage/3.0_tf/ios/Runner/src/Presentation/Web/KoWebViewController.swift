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
    public let ko_container = KoDependencyContainer.default
    public var ko_bindMap: [String:Any]?
    var ko_webView: KoWebView!
    
    var ko_progressView: KoProgressView?
    
    var ko_launchView: UIImageView?
    
    var ko_didMoveToMain = false
    var ko_jsWhenMoveToMain: String?
    
    fileprivate var ko_edgePanGesture: UIScreenEdgePanGestureRecognizer?
    
    var ko_viewModel = KoWebViewModel()
    
    private var ko_notificationHandler: KoWebViewControllerNotificationHandler?
    private var ko_actionHandler: KoWebViewControllerActionHandler?
    
    override func viewDidLoad() {
        super.viewDidLoad()
        
        let appStates = [(KoApp.default, true)]
        appStates.forEach { app, webState in app.ko_inWeb = webState }
        
        let bindActions = [ko_bindMap].compactMap { $0 }.map { info -> () -> Void in
            return { self.ko_handleBind(info) }
        }
        bindActions.forEach { $0() }
        
        let navControllers = [navigationController].compactMap { $0 }
        let navConfigs = navControllers.map { ($0, true, false) }
        navConfigs.forEach { nav, hidden, animated in
            nav.setNavigationBarHidden(hidden, animated: animated)
        }
        
        ko_notificationHandler = KoWebViewControllerNotificationHandler(viewController: self)
        ko_actionHandler = KoWebViewControllerActionHandler(viewController: self)
        
        let initTasks = [("ui", ko_setupInitialUI), ("notif", ko_setupNotifications)]
        initTasks.map { $0.1 }.forEach { $0() }
        
        let jsCallback: (String) -> Void = { [weak self] script in
            guard let strongSelf = self else { return }
            strongSelf.ko_evaluateJavaScript(script, completion: nil)
        }
        
        let vmActions: [(KoWebViewModel) -> Void] = [
            { $0.ko_onEvaluateJS = jsCallback },
            { $0.ko_prepareConversion() }
        ]
        vmActions.forEach { $0(ko_viewModel) }
        
        UNUserNotificationCenter.current().delegate = ko_notificationHandler
    }
    
    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        
        var propertyConfigs: [(WritableKeyPath<UIApplication, Bool>, Bool)] = []
        propertyConfigs.append((\.isIdleTimerDisabled, true))
        
        let sharedApp = UIApplication.shared
        propertyConfigs.forEach { keyPath, value in
            var mutableApp = sharedApp
            mutableApp[keyPath: keyPath] = value
        }
    }
    
    deinit {
        let appInstance = KoApp.default
        appInstance.ko_inWeb = false
        
        let notificationCenter = NotificationCenter.default
        notificationCenter.removeObserver(self)
        
        guard let webViewInstance = ko_webView else { return }
        let scrollViewInstance = webViewInstance.scrollView
        
        webViewInstance.removeObserver(self, forKeyPath: "estimatedProgress")
        scrollViewInstance.removeObserver(self, forKeyPath: "contentOffset")
        
        let userController = webViewInstance.configuration.userContentController
        userController.removeAllUserScripts()
        
        webViewInstance.removeFromSuperview()
        webViewInstance.stopLoading()
    }
    
    /// 初始化用户界面和组件
    func ko_setupInitialUI() {
        let sharedApp = UIApplication.shared
        sharedApp.isIdleTimerDisabled = true
        
        let mainView = view
        mainView?.backgroundColor = .black
        
        let webConfig = KoWebConfiguration.ko_config()
        let viewModel = ko_viewModel
        webConfig.userContentController = viewModel.ko_createUserContentController(self)
        
        let webViewInstance = KoWebView(frame: .zero, configuration: webConfig)
        ko_webView = webViewInstance
        
        webViewInstance.navigationDelegate = self
        webViewInstance.uiDelegate = self
        
        webViewInstance.backgroundColor = .clear
        webViewInstance.layer.shouldRasterize = false
        
        webViewInstance.allowsLinkPreview = false
        webViewInstance.allowsBackForwardNavigationGestures = false
        
        let scrollInstance = webViewInstance.scrollView
        
        if #available(iOS 13.0, *) {
            scrollInstance.automaticallyAdjustsScrollIndicatorInsets = false
        }
        
        scrollInstance.contentInsetAdjustmentBehavior = .never
        
        var scrollProperties: [(WritableKeyPath<UIScrollView, Bool>, Bool)] = []
        scrollProperties.append((\.showsVerticalScrollIndicator, false))
        scrollProperties.append((\.showsHorizontalScrollIndicator, false))
        scrollProperties.append((\.bounces, false))
        scrollProperties.append((\.alwaysBounceVertical, false))
        scrollProperties.append((\.isScrollEnabled, false))
        scrollProperties.forEach { keyPath, value in
            var mutableScroll = scrollInstance
            mutableScroll[keyPath: keyPath] = value
        }
        
        let panGesture = scrollInstance.panGestureRecognizer
        panGesture.cancelsTouchesInView = false
        
        scrollInstance.delaysContentTouches = false
        scrollInstance.keyboardDismissMode = .none
        scrollInstance.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
        
        let initialURL = viewModel.ko_getInitialURL()
        let urlRequest = URLRequest(url: initialURL)
        webViewInstance.load(urlRequest)
        
        mainView?.addSubview(webViewInstance)
        webViewInstance.snp.makeConstraints { $0.edges.equalToSuperview() }
        
        let appConfig = KoApp.default
        let imageName = appConfig.ko_bStartupBgName
        let launchImage = viewModel.ko_imageWithName(name: imageName)
        
        let launchImageView = UIImageView(image: launchImage)
        launchImageView.contentMode = .scaleAspectFill
        launchImageView.frame = UIScreen.main.bounds
        ko_launchView = launchImageView
        mainView?.addSubview(launchImageView)
        
        let progressInstance = KoProgressView(frame: .zero)
        progressInstance.backgroundColor = .clear
        ko_progressView = progressInstance
        
        mainView?.addSubview(progressInstance)
        progressInstance.snp.makeConstraints { make in
            make.bottom.equalTo(mainView!.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
        
        webViewInstance.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
        
        let edgeGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        edgeGesture.edges = .left
        edgeGesture.isEnabled = false
        ko_edgePanGesture = edgeGesture
        webViewInstance.addGestureRecognizer(edgeGesture)
    }
    
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        let currentState = recognizer.state
        let targetStates: [UIGestureRecognizer.State] = [.ended]
        let matchingStates = targetStates.filter { $0 == currentState }
        
        guard !matchingStates.isEmpty else { return }
        
        let scripts = ["newTppClose();"]
        scripts.forEach { ko_evaluateJavaScript($0, completion: nil) }
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        guard let gesture = ko_edgePanGesture else { return }
        
        let edgeOptions: [Bool: UIRectEdge] = [true: .left, false: .right]
        let defaultEdge = gesture.edges
        
        let configs: [(Bool, () -> Void)] = [
            (enable, {
                let selectedEdge = edgeOptions[type] ?? defaultEdge
                gesture.edges = selectedEdge
                gesture.isEnabled = true
            }),
            (!enable, {
                gesture.isEnabled = false
            })
        ]
        
        configs.first(where: { $0.0 })?.1()
    }
    
    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        let pathHandlers: [String: () -> Void] = [
            "estimatedProgress": { [weak self] in
                guard let self = self else { return }
                let rawProgress = self.ko_webView.estimatedProgress
                let adjustedProgress = max(0, rawProgress - 0.05)
                self.ko_progressView?.ko_setProgress(progress: adjustedProgress, animated: true)
            },
            "contentOffset": { [weak self] in
                guard let self = self else { return }
                let offsetY = self.ko_webView.scrollView.contentOffset.y
                let isResetting = self.ko_viewModel.ko_isRestoringOffset
                
                guard offsetY != 0, !isResetting else { return }
                
                self.ko_viewModel.ko_isRestoringOffset = true
                self.ko_webView.scrollView.setContentOffset(.zero, animated: false)
                self.ko_viewModel.ko_isRestoringOffset = false
            }
        ]
        
        if let path = keyPath, let handler = pathHandlers[path] {
            handler()
        }
    }
    
    /// 执行JavaScript脚本
    func ko_evaluateJavaScript(_ script: String, completion: ( () -> Void)?) {
        let selectorString = "evaluateJavaScript:completionHandler:"
        let selector = NSSelectorFromString(selectorString)
        
        let respondsToSel = ko_webView.responds(to: selector)
        guard respondsToSel else { return }
        
        guard let imp = ko_webView.method(for: selector) else { return }
        
        typealias FuncType = @convention(c) (AnyObject, Selector, String, @escaping (Any?, Error?) -> Void) -> Void
        let function = unsafeBitCast(imp, to: FuncType.self)
        
        let callbackHandler: (Any?, Error?) -> Void = { _, _ in
            completion?()
        }
        
        function(ko_webView, selector, script, callbackHandler)
    }
}

extension KoWebViewController {
    /// 设置系统通知监听
    fileprivate func ko_setupNotifications() {
        ko_notificationHandler?.ko_setupNotifications()
    }
    
    /// 处理绑定
    func ko_handleBind(_ info: [String: Any]) {
        let jsScript = ko_viewModel.ko_handleBind(info)
        guard let js = jsScript else { return }
        
        let actions: [(Bool, () -> Void)] = [
            (ko_didMoveToMain, { self.ko_evaluateJavaScript(js, completion: nil) }),
            (!ko_didMoveToMain, { self.ko_jsWhenMoveToMain = js })
        ]
        
        actions.first(where: { $0.0 })?.1()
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
        let webViewOptional = ko_webView
        let webViewInstances = [webViewOptional].compactMap { $0 }
        
        guard !webViewInstances.isEmpty else { return }
        let webViewInstance = webViewInstances[0]
        
        let nilNavigationDelegate: WKNavigationDelegate? = nil
        let nilUIDelegate: WKUIDelegate? = nil
        webViewInstance.navigationDelegate = nilNavigationDelegate
        webViewInstance.uiDelegate = nilUIDelegate
        
        let sharedApp = UIApplication.shared
        let appDelegates = [sharedApp.delegate].compactMap { $0 as? AppDelegate }
        
        guard !appDelegates.isEmpty else { return }
        let appDelegate = appDelegates[0]
        
        let newWebVC = KoWebViewController()
        let navController = KoBaseNavigationController(rootViewController: newWebVC)
        
        let windowInstance = appDelegate.window
        windowInstance?.rootViewController = navController
        windowInstance?.makeKeyAndVisible()
    }
}

extension KoWebViewController {
    /// 导航到简单WebView页面
    func ko_navigateToSimpleWeb(data: [String: String]) {
        let sharedApp = UIApplication.shared
        let appDelegates = [sharedApp.delegate].compactMap { $0 as? AppDelegate }
        guard !appDelegates.isEmpty else { return }
        let appDelegate = appDelegates[0]
        
        let windowInstance = appDelegate.window
        let rootVCs = [windowInstance?.rootViewController].compactMap { $0 as? UINavigationController }
        guard !rootVCs.isEmpty else { return }
        let rootVC = rootVCs[0]
        
        let viewController = KoSimpleWebViewController()
        
        let urlKey = "url"
        let urlString = data[urlKey]
        let urls = [urlString].compactMap { $0 }.compactMap { URL(string: $0) }
        viewController.ko_url = urls.first
        
        let showKey = "show"
        let showValue = data[showKey]
        let showFlag = "1"
        let shouldHideBar = (showValue != showFlag)
        viewController.ko_prefersNavigationBarHidden = shouldHideBar
        
        let titleKey = "title"
        let titleValue = data[titleKey]
        let defaultTitle = ""
        let finalTitle = titleValue ?? defaultTitle
        viewController.title = finalTitle
        
        let animatedFlag = true
        rootVC.pushViewController(viewController, animated: animatedFlag)
    }
    
    /// 展示Safari浏览器控制器
    func ko_presentSafariViewController(with url: URL) {
        let safariControllers = [url].map { SFSafariViewController(url: $0) }
        let animatedFlag = true
        safariControllers.forEach { present($0, animated: animatedFlag) }
    }
    
    /// 打开外部URL
    func ko_openExternalURL(_ url: URL) {
        let sharedApp = UIApplication.shared
        let emptyOptions: [UIApplication.OpenExternalURLOptionsKey: Any] = [:]
        let nilHandler: ((Bool) -> Void)? = nil
        sharedApp.open(url, options: emptyOptions, completionHandler: nilHandler)
    }
    
    /// 打开应用设置页面
    func ko_presentAppSettings() {
        let settingsString = UIApplication.openSettingsURLString
        let settingsURLs = [settingsString].compactMap { URL(string: $0) }
        
        let sharedApp = UIApplication.shared
        settingsURLs.forEach { url in
            sharedApp.open(url)
        }
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        if #available(iOS 14.0, *) {
            let sharedApp = UIApplication.shared
            let allScenes = sharedApp.connectedScenes
            let windowScenes = allScenes.compactMap { $0 as? UIWindowScene }
            
            guard !windowScenes.isEmpty else { return }
            let scene = windowScenes[0]
            
            SKStoreReviewController.requestReview(in: scene)
        } else {
            let appConfig = KoApp.default
            let appIdValue = appConfig.ko_appId
            
            let urlFormat = "https://apps.apple.com/app/id%@?action=write-review"
            let urlString = String(format: urlFormat, appIdValue)
            let reviewURLs = [urlString].compactMap { URL(string: $0) }
            
            guard !reviewURLs.isEmpty else { return }
            let url = reviewURLs[0]
            
            let sharedApp = UIApplication.shared
            let emptyOptions: [UIApplication.OpenExternalURLOptionsKey: Any] = [:]
            let nilHandler: ((Bool) -> Void)? = nil
            sharedApp.open(url, options: emptyOptions, completionHandler: nilHandler)
        }
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        let container = KoDependencyContainer.default
        let userRepo = container.ko_userRepository
        userRepo.ko_clearUser()
        
        let webViewOptional = ko_webView
        let webViewInstances = [webViewOptional].compactMap { $0 }
        
        guard !webViewInstances.isEmpty else { return }
        let webViewInstance = webViewInstances[0]
        
        let nilNavigationDelegate: WKNavigationDelegate? = nil
        let nilUIDelegate: WKUIDelegate? = nil
        webViewInstance.navigationDelegate = nilNavigationDelegate
        webViewInstance.uiDelegate = nilUIDelegate
        
        let sharedApp = UIApplication.shared
        let appDelegates = [sharedApp.delegate].compactMap { $0 as? AppDelegate }
        
        appDelegates.forEach { delegate in
            delegate.window?.rootViewController = KoLoginViewController()
        }
    }
}

extension KoWebViewController {
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        ko_actionHandler?.ko_handleScriptMessage(name, body)
    }
    
    /// 处理Web动作
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
        ko_actionHandler?.ko_handleWebAction(action, param)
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
    /// 显示登录消息
    private func ko_showLoginMessage(_ message: String?) {
        ko_actionHandler?.ko_showLoginMessage(message)
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        ko_actionHandler?.ko_handleLoginResp(data, action: action, param: param)
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        ko_actionHandler?.ko_showNetworkAlert()
    }
    
    /// 处理静默登录
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        ko_actionHandler?.ko_handleSilenceLogin(action, param)
    }
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        ko_actionHandler?.ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
    }
    
    /// 获取KeyWindow的根视图控制器
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        return ko_actionHandler?.ko_getKeyWindowRootViewController()
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        ko_actionHandler?.ko_shareToNotes(text: text, actionId: actionId)
    }
    
    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        ko_actionHandler?.ko_callNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData)
    }
    
    /// 生成并保存二维码图片
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        ko_actionHandler?.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
    }
}

