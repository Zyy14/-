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
    
    private var ko_scriptHandlers: [String: (Any) -> Void] = [:]
    private var ko_webActionRegistry: [String: ([String: Any]) -> Void] = [:]
    private var ko_uiComponentsContainer: [String: UIView] = [:]
    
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
        /* 原实现保留：
        UIApplication.shared.isIdleTimerDisabled = true;
        view.backgroundColor = .black
        
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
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
        ko_webView.load(URLRequest(url: ko_viewModel.ko_getInitialURL()))
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        
        ko_launchView = UIImageView(image: ko_viewModel.ko_imageWithName(name: KoApp.default.ko_bStartupBgName))
        ko_launchView!.contentMode = .scaleAspectFill
        ko_launchView!.frame = UIScreen.main.bounds
        view.addSubview(ko_launchView!)
        
        ko_progressView = KoProgressView(frame: .zero)
        ko_progressView?.backgroundColor = .clear
        view.addSubview(ko_progressView!)
        ko_progressView!.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
        
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
        
        ko_edgePanGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        ko_edgePanGesture!.edges = .left
        ko_edgePanGesture!.isEnabled = false
        ko_webView.addGestureRecognizer(ko_edgePanGesture!)
        */
        
        ko_applyApplicationSettings()
        
        let webViewConfig = ko_buildWebViewConfiguration()
        ko_webView = ko_createConfiguredWebView(webViewConfig)
        
        ko_attachWebViewToHierarchy()
        ko_setupOverlayComponents()
        ko_registerObserversForWebView()
        ko_configureEdgeGestureRecognizer()
    }
    
    /// 应用全局应用设置
    private func ko_applyApplicationSettings() {
        let settingsMap: [String: Any] = [
            "idleTimer": true,
            "backgroundColor": UIColor.black
        ]
        
        if let idleTimerValue = settingsMap["idleTimer"] as? Bool {
            UIApplication.shared.isIdleTimerDisabled = idleTimerValue
        }
        
        if let bgColor = settingsMap["backgroundColor"] as? UIColor {
            view.backgroundColor = bgColor
        }
    }
    
    /// 构建 WebView 配置对象
    private func ko_buildWebViewConfiguration() -> WKWebViewConfiguration {
        let baseConfig = KoWebConfiguration.ko_config()
        baseConfig.userContentController = ko_viewModel.ko_createUserContentController(self)
        return baseConfig
    }
    
    /// 创建并配置 WebView 实例
    private func ko_createConfiguredWebView(_ config: WKWebViewConfiguration) -> KoWebView {
        let webInstance = KoWebView(frame: .zero, configuration: config)
        
        ko_applyWebViewBasicProperties(webInstance)
        ko_configureWebViewScrollBehavior(webInstance)
        ko_applyWebViewNavigationSettings(webInstance)
        ko_initiateWebViewContentLoading(webInstance)
        
        return webInstance
    }
    
    /// 应用 WebView 基础属性
    private func ko_applyWebViewBasicProperties(_ webInstance: KoWebView) {
        let propertyConfigs: [[String: Any]] = [
            ["key": "backgroundColor", "value": UIColor.clear],
            ["key": "shouldRasterize", "value": false],
            ["key": "navigationDelegate", "value": self],
            ["key": "uiDelegate", "value": self]
        ]
        
        for config in propertyConfigs {
            if let key = config["key"] as? String {
                switch key {
                case "backgroundColor":
                    if let color = config["value"] as? UIColor {
                        webInstance.backgroundColor = color
                    }
                case "shouldRasterize":
                    if let rasterize = config["value"] as? Bool {
                        webInstance.layer.shouldRasterize = rasterize
                    }
                case "navigationDelegate":
                    webInstance.navigationDelegate = self
                case "uiDelegate":
                    webInstance.uiDelegate = self
                default:
                    break
                }
            }
        }
    }
    
    /// 配置 WebView 滚动行为
    private func ko_configureWebViewScrollBehavior(_ webInstance: KoWebView) {
        let scrollView = webInstance.scrollView
        
        if #available(iOS 13.0, *) {
            scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        }
        
        let scrollConfigs: [String: Any] = [
            "contentInsetAdjustment": UIScrollView.ContentInsetAdjustmentBehavior.never,
            "verticalIndicator": false,
            "horizontalIndicator": false,
            "bounces": false,
            "alwaysBounceVertical": false,
            "cancelsTouches": false,
            "delaysContent": false,
            "scrollEnabled": false,
            "keyboardDismiss": UIScrollView.KeyboardDismissMode.none
        ]
        
        scrollView.contentInsetAdjustmentBehavior = scrollConfigs["contentInsetAdjustment"] as! UIScrollView.ContentInsetAdjustmentBehavior
        scrollView.showsVerticalScrollIndicator = scrollConfigs["verticalIndicator"] as! Bool
        scrollView.showsHorizontalScrollIndicator = scrollConfigs["horizontalIndicator"] as! Bool
        scrollView.bounces = scrollConfigs["bounces"] as! Bool
        scrollView.alwaysBounceVertical = scrollConfigs["alwaysBounceVertical"] as! Bool
        scrollView.panGestureRecognizer.cancelsTouchesInView = scrollConfigs["cancelsTouches"] as! Bool
        scrollView.delaysContentTouches = scrollConfigs["delaysContent"] as! Bool
        scrollView.isScrollEnabled = scrollConfigs["scrollEnabled"] as! Bool
        scrollView.keyboardDismissMode = scrollConfigs["keyboardDismiss"] as! UIScrollView.KeyboardDismissMode
        
        scrollView.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
    }
    
    /// 应用 WebView 导航设置
    private func ko_applyWebViewNavigationSettings(_ webInstance: KoWebView) {
        let navigationSettings: [String: Bool] = [
            "linkPreview": false,
            "backForwardGestures": false
        ]
        
        webInstance.allowsLinkPreview = navigationSettings["linkPreview"]!
        webInstance.allowsBackForwardNavigationGestures = navigationSettings["backForwardGestures"]!
    }
    
    /// 启动 WebView 内容加载
    private func ko_initiateWebViewContentLoading(_ webInstance: KoWebView) {
        let targetURL = ko_viewModel.ko_getInitialURL()
        let request = URLRequest(url: targetURL)
        webInstance.load(request)
    }
    
    /// 将 WebView 添加到视图层次
    private func ko_attachWebViewToHierarchy() {
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }
    
    /// 设置覆盖层组件
    private func ko_setupOverlayComponents() {
        ko_buildAndAttachLaunchScreen()
        ko_buildAndAttachProgressIndicator()
    }
    
    /// 构建并附加启动屏幕
    private func ko_buildAndAttachLaunchScreen() {
        let imageName = KoApp.default.ko_bStartupBgName
        let startupImage = ko_viewModel.ko_imageWithName(name: imageName)
        
        let launchImageView = UIImageView(image: startupImage)
        launchImageView.contentMode = .scaleAspectFill
        launchImageView.frame = UIScreen.main.bounds
        
        view.addSubview(launchImageView)
        ko_launchView = launchImageView
    }
    
    /// 构建并附加进度指示器
    private func ko_buildAndAttachProgressIndicator() {
        let progressIndicator = KoProgressView(frame: .zero)
        progressIndicator.backgroundColor = .clear
        
        view.addSubview(progressIndicator)
        progressIndicator.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
        
        ko_progressView = progressIndicator
    }
    
    /// 注册 WebView 观察者
    private func ko_registerObserversForWebView() {
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
    }
    
    /// 配置边缘手势识别器
    private func ko_configureEdgeGestureRecognizer() {
        let edgeGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        edgeGesture.edges = .left
        edgeGesture.isEnabled = false
        
        ko_webView.addGestureRecognizer(edgeGesture)
        ko_edgePanGesture = edgeGesture
    }
    
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        /* 原实现保留：
        if recognizer.state == .ended {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
        */
        
        guard recognizer.state == .ended else { return }
        
        let closeScript = "newTppClose();"
        ko_evaluateJavaScript(closeScript, completion: nil)
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        /* 原实现保留：
        if enable {
            ko_edgePanGesture?.edges = type ? .left : .right
            ko_edgePanGesture?.isEnabled = true
        } else {
            ko_edgePanGesture?.isEnabled = false
        }
        */
        
        guard let gesture = ko_edgePanGesture else { return }
        
        if enable {
            gesture.edges = type ? .left : .right
            gesture.isEnabled = true
        } else {
            gesture.isEnabled = false
        }
    }
    
    
    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        /* 原实现保留：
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
        */
        
        guard let observedKeyPath = keyPath else { return }
        
        let observationHandlers: [String: () -> Void] = [
            "estimatedProgress": { [weak self] in
                guard let self = self else { return }
                let rawProgress = self.ko_webView.estimatedProgress
                let adjustedProgress = max(0, rawProgress - 0.05)
                self.ko_progressView?.ko_setProgress(progress: adjustedProgress, animated: true)
            },
            "contentOffset": { [weak self] in
                guard let self = self else { return }
                let currentOffset = self.ko_webView.scrollView.contentOffset.y
                let isRestoring = self.ko_viewModel.ko_isRestoringOffset
                
                guard currentOffset != 0 && !isRestoring else { return }
                
                self.ko_viewModel.ko_isRestoringOffset = true
                self.ko_webView.scrollView.setContentOffset(.zero, animated: false)
                self.ko_viewModel.ko_isRestoringOffset = false
            }
        ]
        
        if let handler = observationHandlers[observedKeyPath] {
            handler()
        }
    }
    
    
    
    /// 执行JavaScript脚本
    func ko_evaluateJavaScript(_ script: String, completion: ( () -> Void)?) {
        /* 原实现保留：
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
        */
        
        ko_webView.evaluateJavaScript(script) { _, _ in
            completion?()
        }
    }
}

extension KoWebViewController {
    /// 设置系统通知监听
    fileprivate func ko_setupNotifications() {
        /* 原实现保留：
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_notifyScreenshotTaken),
            name: UIApplication.userDidTakeScreenshotNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_notifyScreenRecordingChanged),
            name: UIScreen.capturedDidChangeNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_handleAppBecomeActive),
            name: UIApplication.didBecomeActiveNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_handleAppEnterBackground),
            name: UIApplication.didEnterBackgroundNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_handleKeyboardNotification(_:)),
            name: UIResponder.keyboardWillChangeFrameNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_onBindInviteCode(_:)),
            name: Notification.Name(rawValue: "BindInviteCodeNotification"),
            object: nil
        )
        */
        
        let notificationConfigs = ko_buildNotificationConfigurations()
        ko_registerNotificationObservers(notificationConfigs)
    }
    
    /// 构建通知配置列表
    private func ko_buildNotificationConfigurations() -> [[String: Any]] {
        return [
            [
                "name": UIApplication.userDidTakeScreenshotNotification,
                "selector": #selector(ko_notifyScreenshotTaken)
            ],
            [
                "name": UIScreen.capturedDidChangeNotification,
                "selector": #selector(ko_notifyScreenRecordingChanged)
            ],
            [
                "name": UIApplication.didBecomeActiveNotification,
                "selector": #selector(ko_handleAppBecomeActive)
            ],
            [
                "name": UIApplication.didEnterBackgroundNotification,
                "selector": #selector(ko_handleAppEnterBackground)
            ],
            [
                "name": UIResponder.keyboardWillChangeFrameNotification,
                "selector": #selector(ko_handleKeyboardNotification(_:))
            ],
            [
                "name": Notification.Name(rawValue: "BindInviteCodeNotification"),
                "selector": #selector(ko_onBindInviteCode(_:))
            ]
        ]
    }
    
    /// 注册通知观察者
    private func ko_registerNotificationObservers(_ configs: [[String: Any]]) {
        let center = NotificationCenter.default
        
        for config in configs {
            if let notificationName = config["name"] as? Notification.Name,
               let selectorValue = config["selector"] as? Selector {
                center.addObserver(self, selector: selectorValue, name: notificationName, object: nil)
            }
        }
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        /* 原实现保留：
        if let info = n.userInfo as? Dictionary<String, Any> {
            ko_handleBind(info)
        }
        */
        
        guard let bindInfo = n.userInfo as? Dictionary<String, Any> else { return }
        ko_handleBind(bindInfo)
    }
    
    
    func ko_handleBind(_ info: [String: Any]) {
        /* 原实现保留：
        if let js = ko_viewModel.ko_handleBind(info) {
            if ko_didMoveToMain {
                ko_evaluateJavaScript(js, completion: nil)
            } else {
                ko_jsWhenMoveToMain = js
            }
        }
        */
        
        guard let jsScript = ko_viewModel.ko_handleBind(info) else { return }
        
        let bindStrategy = ko_determineBindExecutionStrategy()
        ko_executeBindScript(jsScript, bindStrategy)
    }
    
    /// 确定绑定执行策略
    private func ko_determineBindExecutionStrategy() -> String {
        return ko_didMoveToMain ? "immediate" : "deferred"
    }
    
    /// 执行绑定脚本
    private func ko_executeBindScript(_ script: String, _ strategy: String) {
        switch strategy {
        case "immediate":
            ko_evaluateJavaScript(script, completion: nil)
        case "deferred":
            ko_jsWhenMoveToMain = script
        default:
            break
        }
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        /* 原实现保留：
        UIApplication.shared.isIdleTimerDisabled = true
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: "resumed")
        ko_evaluateJavaScript(jsScript, completion: nil)
        */
        
        UIApplication.shared.isIdleTimerDisabled = true
        ko_notifyWebOfLifecycleChange("resumed")
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        /* 原实现保留：
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: "paused")
        ko_evaluateJavaScript(jsScript, completion: nil)
        */
        
        ko_notifyWebOfLifecycleChange("paused")
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        /* 原实现保留：
        let jsScript = ko_viewModel.ko_buildScreenshotScript()
        ko_evaluateJavaScript(jsScript, completion: nil)
        */
        
        let screenshotScript = ko_viewModel.ko_buildScreenshotScript()
        ko_evaluateJavaScript(screenshotScript, completion: nil)
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        /* 原实现保留：
        let isRecording = UIScreen.main.isCaptured
        let jsScript = ko_viewModel.ko_buildScreenRecordingScript(isRecording: isRecording)
        ko_evaluateJavaScript(jsScript, completion: nil)
        */
        
        let captureState = UIScreen.main.isCaptured
        let recordingScript = ko_viewModel.ko_buildScreenRecordingScript(isRecording: captureState)
        ko_evaluateJavaScript(recordingScript, completion: nil)
    }
    
    /// 通知 Web 层生命周期变化
    private func ko_notifyWebOfLifecycleChange(_ state: String) {
        let lifecycleScript = ko_viewModel.ko_buildAppLifecycleScript(state: state)
        ko_evaluateJavaScript(lifecycleScript, completion: nil)
    }
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        /* 原实现保留：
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
        */
        
        guard let keyboardInfo = ko_extractKeyboardInfo(notification) else { return }
        
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        ko_scheduleKeyboardInsetUpdate(keyboardInfo)
    }
    
    /// 提取键盘信息
    private func ko_extractKeyboardInfo(_ notification: Notification) -> [String: Any]? {
        guard let userInfo = notification.userInfo,
              let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let window = UIApplication.shared.windows.first,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return nil }
        
        let calculatedHeight = window.frame.height - endFrame.origin.y
        
        return [
            "height": calculatedHeight,
            "duration": duration,
            "isHiding": calculatedHeight == 0
        ]
    }
    
    /// 计划键盘插入更新
    private func ko_scheduleKeyboardInsetUpdate(_ info: [String: Any]) {
        guard let height = info["height"] as? CGFloat,
              let duration = info["duration"] as? Double,
              let isHiding = info["isHiding"] as? Bool
        else { return }
        
        let delay = isHiding ? 0.1 : 0.0
        let effectiveDuration = isHiding ? 0.0 : duration
        
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delay) { [weak self] in
            self?.ko_applyKeyboardInset(height, effectiveDuration)
        }
    }
    
    /// 应用键盘插入
    private func ko_applyKeyboardInset(_ height: CGFloat, _ duration: Double) {
        let insetScript = ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: duration)
        ko_evaluateJavaScript(insetScript, completion: nil)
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
        /* 原实现保留：
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate, let rootVC = appDelegate.window?.rootViewController as? UINavigationController else {
            return
        }
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"] != nil ? URL(string: data["url"]!) : nil
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        rootVC.pushViewController(vc, animated: true)
        */
        
        guard let navigationController = ko_obtainNavigationController() else { return }
        
        let webViewController = ko_constructSimpleWebViewController(data)
        navigationController.pushViewController(webViewController, animated: true)
    }
    
    /// 获取导航控制器
    private func ko_obtainNavigationController() -> UINavigationController? {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate,
              let navController = appDelegate.window?.rootViewController as? UINavigationController
        else { return nil }
        
        return navController
    }
    
    /// 构造简单 Web 视图控制器
    private func ko_constructSimpleWebViewController(_ data: [String: String]) -> KoSimpleWebViewController {
        let controller = KoSimpleWebViewController()
        
        let configMap: [String: Any?] = [
            "url": ko_parseURLFromData(data),
            "showNavBar": data["show"] == "1",
            "title": data["title"] ?? ""
        ]
        
        controller.ko_url = configMap["url"] as? URL
        controller.ko_prefersNavigationBarHidden = !(configMap["showNavBar"] as! Bool)
        controller.title = configMap["title"] as? String
        
        return controller
    }
    
    /// 从数据中解析 URL
    private func ko_parseURLFromData(_ data: [String: String]) -> URL? {
        guard let urlString = data["url"] else { return nil }
        return URL(string: urlString)
    }
    
    /// 展示Safari浏览器控制器
    func ko_presentSafariViewController(with url: URL) {
        /* 原实现保留：
        present(SFSafariViewController(url: url), animated: true)
        */
        
        let safariController = SFSafariViewController(url: url)
        present(safariController, animated: true)
    }
    
    /// 打开外部URL
    func ko_openExternalURL(_ url: URL) {
        /* 原实现保留：
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
        */
        
        let openOptions: [UIApplication.OpenExternalURLOptionsKey: Any] = [:]
        UIApplication.shared.open(url, options: openOptions, completionHandler: nil)
    }
    
    /// 打开应用设置页面
    func ko_presentAppSettings() {
        /* 原实现保留：
        if let url = URL(string: UIApplication.openSettingsURLString) {
            UIApplication.shared.open(url)
        }
        */
        
        guard let settingsURLString = UIApplication.openSettingsURLString as String?,
              let settingsURL = URL(string: settingsURLString)
        else { return }
        
        UIApplication.shared.open(settingsURL)
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        /* 原实现保留：
        if #available(iOS 14.0, *) {
            if let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene {
                SKStoreReviewController.requestReview(in: scene)
            }
        } else {
            if let url = URL(string: String(format: "https://apps.apple.com/app/id%@?action=write-review", KoApp.default.ko_appId)) {
                UIApplication.shared.open(url, options: [:], completionHandler: nil)
            }
        }
        */
        
        let reviewStrategy = ko_selectReviewStrategy()
        ko_executeReviewStrategy(reviewStrategy)
    }
    
    /// 选择评价策略
    private func ko_selectReviewStrategy() -> String {
        if #available(iOS 14.0, *) {
            return "inAppReview"
        } else {
            return "externalReview"
        }
    }
    
    /// 执行评价策略
    private func ko_executeReviewStrategy(_ strategy: String) {
        switch strategy {
        case "inAppReview":
            if #available(iOS 14.0, *) {
                ko_requestInAppReview()
            }
        case "externalReview":
            ko_requestExternalReview()
        default:
            break
        }
    }
    
    /// 请求应用内评价
    @available(iOS 14.0, *)
    private func ko_requestInAppReview() {
        if let windowScene = UIApplication.shared.connectedScenes.first as? UIWindowScene {
            SKStoreReviewController.requestReview(in: windowScene)
        }
    }
    
    /// 请求外部评价
    private func ko_requestExternalReview() {
        let appId = KoApp.default.ko_appId
        let reviewURLString = "https://apps.apple.com/app/id" + appId + "?action=write-review"
        
        if let reviewURL = URL(string: reviewURLString) {
            UIApplication.shared.open(reviewURL, options: [:], completionHandler: nil)
        }
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        /* 原实现保留：
        KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        if let appdelegate = UIApplication.shared.delegate as? AppDelegate {
            appdelegate.changeRootViewController()
        }
        */
        
        KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        
        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
            appDelegate.changeRootViewController()
        }
    }
}

extension KoWebViewController {
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        /* 原实现保留：
        switch name {
        case "EnableEdgePan":
            guard let dict = body as? [String: Any],
                  let enable = dict["enable"] as? String,
                  let isLeftEdge = dict["left"] as? String else {
                return
            }
            ko_updateEdgePanGesture(enable: enable == "1", type: isLeftEdge == "1")
            if enable == "1" {
                self.ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
            }
        case "DidMoveToMainPage":
            ko_progressView?.ko_setProgress(progress: 1)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
                guard let self = self, let launch = ko_launchView, ko_launchView?.superview != nil else {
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
        case "newTppClose":
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        case "openVipService":
            ko_evaluateJavaScript("openVipService();", completion: nil)
        case "recharge":
            ko_evaluateJavaScript("recharge();", completion: nil)
        case "Logout":
            ko_switchToLoginScreen()
        case "OpenAppBrowser":
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                ko_presentSafariViewController(with: url)
            }
        case "OpenLink":
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                ko_openExternalURL(url)
            }
        case "LogPurchase":
            guard let dictionary = body as? [String: Any] else {
                return
            }
            ko_viewModel.ko_logPurchase(data: dictionary)
        case "OpenAppStoreReview":
            ko_presentAppStoreReview()
        case "OpenAppSettings":
            ko_presentAppSettings()
        case "OpenInternalWeb":
            if let dictionary = body as? [String: String] {
                ko_navigateToSimpleWeb(data: dictionary)
            }
        case "UpdateLanguage":
            if let lang = body as? String {
                ko_container.ko_languageService.ko_setLanguageCode(lang)
            }
        case "CallNativeAction":
            guard let jsonString = body as? String,
                  let data = jsonString.data(using: .utf8),
                  let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let action = dict["action"] as? String,
                  let param = dict["param"] as? [String: Any]
            else {
                break
            }
            ko_handleWebAction(action, param)
        case "OpenAppPurchase":
            if let dictionary = body as? [String: Any] {
                ko_openInAppPurchase(data: dictionary)
            }
        default:
            break
        }
        */
        
        ko_initializeMessageHandlersIfNeeded()
        
        guard let handler = ko_scriptHandlers[name] else { return }
        handler(body)
    }
    
    /// 初始化消息处理器
    private func ko_initializeMessageHandlersIfNeeded() {
        guard ko_scriptHandlers.isEmpty else { return }
        
        ko_scriptHandlers = ko_buildScriptMessageHandlers()
    }
    
    /// 构建脚本消息处理器映射
    private func ko_buildScriptMessageHandlers() -> [String: (Any) -> Void] {
        var handlers: [String: (Any) -> Void] = [:]
        
        handlers["EnableEdgePan"] = { [weak self] body in
            self?.ko_processEdgePanMessage(body)
        }
        
        handlers["DidMoveToMainPage"] = { [weak self] _ in
            self?.ko_processMainPageTransition()
        }
        
        handlers["newTppClose"] = { [weak self] _ in
            self?.ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
        
        handlers["openVipService"] = { [weak self] _ in
            self?.ko_evaluateJavaScript("openVipService();", completion: nil)
        }
        
        handlers["recharge"] = { [weak self] _ in
            self?.ko_evaluateJavaScript("recharge();", completion: nil)
        }
        
        handlers["Logout"] = { [weak self] _ in
            self?.ko_switchToLoginScreen()
        }
        
        handlers["OpenAppBrowser"] = { [weak self] body in
            self?.ko_processAppBrowserMessage(body)
        }
        
        handlers["OpenLink"] = { [weak self] body in
            self?.ko_processExternalLinkMessage(body)
        }
        
        handlers["LogPurchase"] = { [weak self] body in
            self?.ko_processPurchaseLogMessage(body)
        }
        
        handlers["OpenAppStoreReview"] = { [weak self] _ in
            self?.ko_presentAppStoreReview()
        }
        
        handlers["OpenAppSettings"] = { [weak self] _ in
            self?.ko_presentAppSettings()
        }
        
        handlers["OpenInternalWeb"] = { [weak self] body in
            self?.ko_processInternalWebMessage(body)
        }
        
        handlers["UpdateLanguage"] = { [weak self] body in
            self?.ko_processLanguageUpdateMessage(body)
        }
        
        handlers["CallNativeAction"] = { [weak self] body in
            self?.ko_processNativeActionCall(body)
        }
        
        handlers["OpenAppPurchase"] = { [weak self] body in
            self?.ko_processAppPurchaseMessage(body)
        }
        
        return handlers
    }
    
    /// 处理边缘滑动消息
    private func ko_processEdgePanMessage(_ body: Any) {
        guard let dict = body as? [String: Any],
              let enableStr = dict["enable"] as? String,
              let leftStr = dict["left"] as? String else { return }
        
        let shouldEnable = enableStr == "1"
        let isLeftEdge = leftStr == "1"
        
        ko_updateEdgePanGesture(enable: shouldEnable, type: isLeftEdge)
        
        if shouldEnable {
            ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
        }
    }
    
    /// 处理主页面过渡
    private func ko_processMainPageTransition() {
        ko_completeProgressIndicator()
        ko_scheduleUITransition()
        ko_markMainPageReached()
        ko_executeDeferredScript()
        
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak self] js in
            guard let self = self else {
                return
            }
            self.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak self] userInfo in
            guard let self = self else {
                return
            }
            self.ko_callNativeActionResult(
                action: "clickLocalNotification",
                code: 1,
                actionId: "0",
                extraData: userInfo
            )
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
    }
    
    /// 完成进度指示器并安排过渡
    private func ko_completeProgressIndicator() {
        ko_progressView?.ko_setProgress(progress: 1)
    }
    
    /// 计划 UI 过渡
    private func ko_scheduleUITransition() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self, let launchView = self.ko_launchView, launchView.superview != nil else { return }
            
            UIView.transition(
                from: launchView,
                to: self.ko_webView,
                duration: 0.1,
                options: [.transitionCrossDissolve, .curveEaseInOut]
            ) { [weak self] _ in
                self?.ko_launchView?.removeFromSuperview()
                self?.ko_progressView?.removeFromSuperview()
                self?.ko_launchView = nil
                self?.ko_progressView = nil
            }
        }
    }
    
    /// 标记主页面已到达
    private func ko_markMainPageReached() {
        ko_didMoveToMain = true
    }
    
    /// 执行延迟脚本
    private func ko_executeDeferredScript() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            guard let self = self, let pendingScript = self.ko_jsWhenMoveToMain else { return }
            
            self.ko_jsWhenMoveToMain = nil
            self.ko_evaluateJavaScript(pendingScript, completion: nil)
        }
    }
    
    /// 处理应用浏览器消息
    private func ko_processAppBrowserMessage(_ body: Any) {
        guard let urlString = body as? String,
              let targetURL = URL(string: urlString) else { return }
        
        ko_presentSafariViewController(with: targetURL)
    }
    
    /// 处理外部链接消息
    private func ko_processExternalLinkMessage(_ body: Any) {
        guard let urlString = body as? String,
              let externalURL = URL(string: urlString) else { return }
        
        ko_openExternalURL(externalURL)
    }
    
    /// 处理购买日志消息
    private func ko_processPurchaseLogMessage(_ body: Any) {
        guard let purchaseData = body as? [String: Any] else { return }
        
        ko_viewModel.ko_logPurchase(data: purchaseData)
    }
    
    /// 处理内部 Web 消息
    private func ko_processInternalWebMessage(_ body: Any) {
        guard let webData = body as? [String: String] else { return }
        
        ko_navigateToSimpleWeb(data: webData)
    }
    
    /// 处理语言更新消息
    private func ko_processLanguageUpdateMessage(_ body: Any) {
        guard let languageCode = body as? String else { return }
        
        ko_container.ko_languageService.ko_setLanguageCode(languageCode)
    }
    
    /// 处理原生操作调用
    private func ko_processNativeActionCall(_ body: Any) {
        guard let actionPayload = ko_parseNativeActionPayload(body) else { return }
        
        ko_handleWebAction(actionPayload.action, actionPayload.param)
    }
    
    /// 解析原生操作负载
    private func ko_parseNativeActionPayload(_ body: Any) -> (action: String, param: [String: Any])? {
        guard let jsonString = body as? String,
              let jsonData = jsonString.data(using: .utf8),
              let parsed = try? JSONSerialization.jsonObject(with: jsonData) as? [String: Any],
              let actionName = parsed["action"] as? String,
              let parameters = parsed["param"] as? [String: Any]
        else { return nil }
        
        return (action: actionName, param: parameters)
    }
    
    /// 处理应用内购买消息
    private func ko_processAppPurchaseMessage(_ body: Any) {
        guard let purchaseInfo = body as? [String: Any] else { return }
        
        ko_openInAppPurchase(data: purchaseInfo)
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
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
        /* 原实现保留：
        guard let actionId = param["actionId"] as? String else {
            return
        }
        switch action {
        case "saveImage":
            guard let width = param["width"] as? CGFloat,
                  let qrUrl = param["qrUrl"] as? String,
                  let text = param["text"] as? String
            else { break }
            ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
            
        case "shareToNotes":
            guard let text = param["text"] as? String else {
                break
            }
            ko_shareToNotes(text: text, actionId: actionId)
        case "sendLocalNotification":
            guard let title = param["title"] as? String,
                  let content = param["content"] as? String,
                  let payload = param["payload"] as? String else {
                ko_callNativeActionResult(action: action, code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
                return
            }
            ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
        case "silenceLogin":
            ko_handleSilenceLogin(action, param)
        case "toCLogout":
            UserDefaults.standard.set(true, forKey: "toC")
            KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        case "isTestFlightInstalled":
            var installed = false
            if let url = URL(string: "itms-beta://") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
        case "onPurchase":
            ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
        case "onCreateOrder":
            ko_container.ko_analyticsService.ko_ajCreateOrderEvent()
            ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
        default:
            break
        }
        */
        
        guard let actionId = param["actionId"] as? String else { return }
        
        ko_initializeWebActionHandlersIfNeeded()
        
        let actionContext: [String: Any] = [
            "actionId": actionId,
            "parameters": param,
            "actionName": action
        ]
        
        ko_dispatchWebAction(action, actionContext)
    }
    
    /// 初始化 Web 操作处理器
    private func ko_initializeWebActionHandlersIfNeeded() {
        guard ko_webActionRegistry.isEmpty else { return }
        
        ko_webActionRegistry = ko_buildWebActionRegistry()
    }
    
    /// 构建 Web 操作注册表
    private func ko_buildWebActionRegistry() -> [String: ([String: Any]) -> Void] {
        var registry: [String: ([String: Any]) -> Void] = [:]
        
        registry["saveImage"] = { [weak self] context in
            self?.ko_executeSaveImageAction(context)
        }
        
        registry["shareToNotes"] = { [weak self] context in
            self?.ko_executeShareToNotesAction(context)
        }
        
        registry["sendLocalNotification"] = { [weak self] context in
            self?.ko_executeSendNotificationAction(context)
        }
        
        registry["silenceLogin"] = { [weak self] context in
            self?.ko_executeSilenceLoginAction(context)
        }
        
        registry["toCLogout"] = { [weak self] _ in
            self?.ko_executeToCLogoutAction()
        }
        
        registry["isTestFlightInstalled"] = { [weak self] context in
            self?.ko_executeTestFlightCheckAction(context)
        }
        
        registry["onPurchase"] = { [weak self] context in
            self?.ko_executeOnPurchaseAction(context)
        }
        
        registry["onCreateOrder"] = { [weak self] context in
            self?.ko_executeCreateOrderAction(context)
        }
        
        return registry
    }
    
    /// 分发 Web 操作
    private func ko_dispatchWebAction(_ action: String, _ context: [String: Any]) {
        guard let handler = ko_webActionRegistry[action] else { return }
        handler(context)
    }
    
    /// 执行保存图片操作
    private func ko_executeSaveImageAction(_ context: [String: Any]) {
        guard let params = context["parameters"] as? [String: Any],
              let actionId = context["actionId"] as? String,
              let width = params["width"] as? CGFloat,
              let qrUrl = params["qrUrl"] as? String,
              let text = params["text"] as? String
        else { return }
        
        ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
    }
    
    /// 执行分享到备忘录操作
    private func ko_executeShareToNotesAction(_ context: [String: Any]) {
        guard let params = context["parameters"] as? [String: Any],
              let actionId = context["actionId"] as? String,
              let text = params["text"] as? String
        else { return }
        
        ko_shareToNotes(text: text, actionId: actionId)
    }
    
    /// 执行发送通知操作
    private func ko_executeSendNotificationAction(_ context: [String: Any]) {
        guard let params = context["parameters"] as? [String: Any],
              let actionId = context["actionId"] as? String,
              let actionName = context["actionName"] as? String
        else { return }
        
        if let title = params["title"] as? String,
           let content = params["content"] as? String,
           let payload = params["payload"] as? String {
            ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
        } else {
            ko_callNativeActionResult(action: actionName, code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
        }
    }
    
    /// 执行静默登录操作
    private func ko_executeSilenceLoginAction(_ context: [String: Any]) {
        guard let actionName = context["actionName"] as? String,
              let params = context["parameters"] as? [String: Any]
        else { return }
        
        ko_handleSilenceLogin(actionName, params)
    }
    
    /// 执行 ToC 登出操作
    private func ko_executeToCLogoutAction() {
        UserDefaults.standard.set(true, forKey: "toC")
        KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        KoRemotePushService.ko_shared.ko_finish(nil)
    }
    
    /// 执行 TestFlight 检查操作
    private func ko_executeTestFlightCheckAction(_ context: [String: Any]) {
        guard let actionName = context["actionName"] as? String,
              let actionId = context["actionId"] as? String
        else { return }
        
        let isInstalled = ko_checkTestFlightAvailability()
        let resultCode = isInstalled ? 1 : 0
        
        ko_callNativeActionResult(action: actionName, code: resultCode, actionId: actionId, extraData: nil)
    }
    
    /// 检查 TestFlight 可用性
    private func ko_checkTestFlightAvailability() -> Bool {
        guard let testFlightURL = URL(string: "itms-beta://") else { return false }
        return UIApplication.shared.canOpenURL(testFlightURL)
    }
    
    /// 执行购买回调操作
    private func ko_executeOnPurchaseAction(_ context: [String: Any]) {
        guard let actionName = context["actionName"] as? String,
              let actionId = context["actionId"] as? String
        else { return }
        
        ko_callNativeActionResult(action: actionName, code: 1, actionId: actionId, extraData: nil)
    }
    
    /// 执行创建订单操作
    private func ko_executeCreateOrderAction(_ context: [String: Any]) {
        guard let actionName = context["actionName"] as? String,
              let actionId = context["actionId"] as? String
        else { return }
        
        ko_container.ko_analyticsService.ko_ajCreateOrderEvent()
        ko_callNativeActionResult(action: actionName, code: 1, actionId: actionId, extraData: nil)
    }
    
    private func ko_showLoginMessage(_ message: String?) {
        guard let messageText = message, !messageText.isEmpty else { return }
        
        let alertConfig: [String: Any?] = [
            "title": nil,
            "message": messageText,
            "style": UIAlertController.Style.alert,
            "buttonTitle": "OK".ko_localized
        ]
        
        ko_presentAlertWithConfig(alertConfig)
    }
    
    /// 根据配置呈现警告框
    private func ko_presentAlertWithConfig(_ config: [String: Any?]) {
        let alertController = UIAlertController(
            title: config["title"] as? String,
            message: config["message"] as? String,
            preferredStyle: config["style"] as! UIAlertController.Style
        )
        
        if let buttonTitle = config["buttonTitle"] as? String {
            let okAction = UIAlertAction(title: buttonTitle, style: .default)
            alertController.addAction(okAction)
        }
        
        present(alertController, animated: true)
    }
    
    /// 启动应用内购买流程
    private func ko_openInAppPurchase(data: [String: Any]) {
        /* 原实现保留：
        guard let goodsCode = data["goodsCode"] as? String else {
            return
        }
        
        ko_container.ko_orderRepository.ko_addLog = { [weak self] json in
            guard let self = self else { return }
            
            let jsScript = self.ko_viewModel.ko_buildIapLogScript(json: json)
            DispatchQueue.main.async {
                self.ko_evaluateJavaScript(jsScript, completion: nil)
            }
        }
        
        var param: [String: String] = [:]
        param["goodsCode"] = goodsCode
        param["payChannel"] = "IAP"
        param["entry"] = (data["paySource"] as? String ?? "")
        param["source"] = (data["invitationId"] as? String ?? "")
        SVProgressHUD.show()
        ko_container.ko_iapService.ko_startPurchase(data: param) { [weak self] status, data in
            guard let self = self else {
                return
            }
            switch status {
            case "success":
                SVProgressHUD.dismiss()
                if let order = data as? [String: Any] {
                    self.ko_callNativeActionResult(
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
        */
        
        guard let goodsCode = data["goodsCode"] as? String else { return }
        
        ko_setupPurchaseLogging()
        
        let purchaseParams = ko_buildPurchaseParameters(data, goodsCode)
        ko_initiatePurchaseFlow(purchaseParams)
    }
    
    /// 设置购买日志记录
    private func ko_setupPurchaseLogging() {
        ko_container.ko_orderRepository.ko_addLog = { [weak self] json in
            self?.ko_logPurchaseEventToWeb(json)
        }
    }
    
    /// 记录购买事件到 Web
    private func ko_logPurchaseEventToWeb(_ json: String) {
        let logScript = ko_viewModel.ko_buildIapLogScript(json: json)
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(logScript, completion: nil)
        }
    }
    
    /// 构建购买参数
    private func ko_buildPurchaseParameters(_ data: [String: Any], _ goodsCode: String) -> [String: String] {
        var parameters: [String: String] = [:]
        
        parameters["goodsCode"] = goodsCode
        parameters["payChannel"] = "IAP"
        parameters["entry"] = data["paySource"] as? String ?? ""
        parameters["source"] = data["invitationId"] as? String ?? ""
        
        return parameters
    }
    
    /// 启动购买流程
    private func ko_initiatePurchaseFlow(_ params: [String: String]) {
        SVProgressHUD.show()
        
        ko_container.ko_iapService.ko_startPurchase(data: params) { [weak self] status, responseData in
            self?.ko_processPurchaseResponse(status, responseData)
        }
    }
    
    /// 处理购买响应
    private func ko_processPurchaseResponse(_ status: String, _ data: Any?) {
        let responseHandlers: [String: (Any?) -> Void] = [
            "success": { [weak self] responseData in
                self?.ko_handlePurchaseSuccess(responseData)
            },
            "failed": { [weak self] responseData in
                self?.ko_handlePurchaseFailure(responseData)
            }
        ]
        
        if let handler = responseHandlers[status] {
            handler(data)
        } else {
            SVProgressHUD.dismiss()
        }
    }
    
    /// 处理购买成功
    private func ko_handlePurchaseSuccess(_ data: Any?) {
        SVProgressHUD.dismiss()
        
        guard let orderInfo = data as? [String: Any] else { return }
        
        ko_callNativeActionResult(
            action: "iapSuccess",
            code: 1,
            actionId: "0",
            extraData: orderInfo
        )
    }
    
    /// 处理购买失败
    private func ko_handlePurchaseFailure(_ data: Any?) {
        let failureMessage: String
        
        if let errorMessage = data as? String {
            failureMessage = "Purchase failed: " + errorMessage
        } else {
            failureMessage = "Purchase failed".ko_localized
        }
        
        SVProgressHUD.showInfo(withStatus: failureMessage)
    }
    
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        /* 原实现保留：
        let result = ko_viewModel.ko_handleLoginResponse(data: data)
        
        if result.success {
            if let jsScript = result.jsScript {
                ko_evaluateJavaScript(jsScript, completion: nil)
            }
            UserDefaults.standard.removeObject(forKey: "toC")
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
                guard let self = self else { return }
                self.ko_callNativeActionResult(action: action, code: 1, actionId: (param["actionId"] as? String) ?? "")
            }
        } else {
            ko_viewModel.ko_isNetworkAvailable { [weak self] available in
                guard let self = self else { return }
                
                if available {
                    if let msg = result.message, !msg.isEmpty {
                        self.ko_showLoginMessage(msg)
                    } else {
                        self.ko_showLoginMessage("No Internet Connection".ko_localized)
                    }
                } else {
                    self.ko_showNetworkAlert()
                }
                
                DispatchQueue.main.async {
                    self.ko_callNativeActionResult(action: action, code: 0, actionId: (param["actionId"] as? String) ?? "")
                }
            }
        }
        */
        
        let loginResult = ko_viewModel.ko_handleLoginResponse(data: data)
        
        if loginResult.success {
            ko_processSuccessfulLogin(loginResult, action, param)
        } else {
            ko_processFailedLogin(loginResult, action, param)
        }
    }
    
    /// 处理成功的登录
    private func ko_processSuccessfulLogin(_ result: (success: Bool, jsScript: String?, message: String?), _ action: String, _ param: [String: Any]) {
        if let script = result.jsScript {
            ko_evaluateJavaScript(script, completion: nil)
        }
        
        UserDefaults.standard.removeObject(forKey: "toC")
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
            guard let self = self else { return }
            
            let actionId = param["actionId"] as? String ?? ""
            self.ko_callNativeActionResult(action: action, code: 1, actionId: actionId)
        }
    }
    
    /// 处理失败的登录
    private func ko_processFailedLogin(_ result: (success: Bool, jsScript: String?, message: String?), _ action: String, _ param: [String: Any]) {
        ko_viewModel.ko_isNetworkAvailable { [weak self] isAvailable in
            self?.ko_handleLoginFailureWithNetworkStatus(isAvailable, result, action, param)
        }
    }
    
    /// 根据网络状态处理登录失败
    private func ko_handleLoginFailureWithNetworkStatus(_ isNetworkAvailable: Bool, _ result: (success: Bool, jsScript: String?, message: String?), _ action: String, _ param: [String: Any]) {
        if isNetworkAvailable {
            if let errorMsg = result.message, !errorMsg.isEmpty {
                ko_showLoginMessage(errorMsg)
            } else {
                ko_showLoginMessage("No Internet Connection".ko_localized)
            }
        } else {
            ko_showNetworkAlert()
        }
        
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            
            let actionId = param["actionId"] as? String ?? ""
            self.ko_callNativeActionResult(action: action, code: 0, actionId: actionId)
        }
    }
    
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        /* 原实现保留：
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
        */
        
        let alertConfig = ko_buildNetworkAlertConfiguration()
        let alertController = ko_createNetworkAlertController(alertConfig)
        
        present(alertController, animated: true)
    }
    
    /// 构建网络警告配置
    private func ko_buildNetworkAlertConfiguration() -> [String: String] {
        return [
            "title": "No Network Connection".ko_localized,
            "message": "No network connection. Please check your internet settings.".ko_localized,
            "cancelButton": "Cancel".ko_localized,
            "settingsButton": "Open Settings".ko_localized
        ]
    }
    
    /// 创建网络警告控制器
    private func ko_createNetworkAlertController(_ config: [String: String]) -> UIAlertController {
        let controller = UIAlertController(
            title: config["title"],
            message: config["message"],
            preferredStyle: .alert
        )
        
        ko_addCancelActionToAlert(controller, config)
        ko_addSettingsActionToAlert(controller, config)
        
        return controller
    }
    
    /// 添加取消操作到警告框
    private func ko_addCancelActionToAlert(_ controller: UIAlertController, _ config: [String: String]) {
        if let cancelTitle = config["cancelButton"] {
            let cancelAction = UIAlertAction(title: cancelTitle, style: .cancel)
            controller.addAction(cancelAction)
        }
    }
    
    /// 添加设置操作到警告框
    private func ko_addSettingsActionToAlert(_ controller: UIAlertController, _ config: [String: String]) {
        if let settingsTitle = config["settingsButton"] {
            let settingsAction = UIAlertAction(title: settingsTitle, style: .default) { _ in
                if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                    UIApplication.shared.open(settingsURL)
                }
            }
            controller.addAction(settingsAction)
        }
    }
    
    
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        /* 原实现保留：
        KoDependencyContainer.default.ko_authService.ko_manualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data, action: action, param: param)
        }
        */
        
        let authService = KoDependencyContainer.default.ko_authService
        
        authService.ko_manualLogin(inviteCode: nil) { [weak self] responseData in
            self?.ko_handleLoginResp(responseData, action: action, param: param)
        }
    }
    
    
    // 通知发送
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        /* 原实现保留：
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
        */
        
        ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { [weak self] success, error in
            self?.ko_deliverNotificationResult(success, error, actionId)
        }
    }
    
    /// 传递通知结果
    private func ko_deliverNotificationResult(_ success: Bool, _ error: String?, _ actionId: String) {
        var resultData: [String: Any]? = nil
        if let errorMessage = error {
            resultData = ["error": errorMessage]
        }
        
        let resultCode = success ? 1 : 0
        
        ko_callNativeActionResult(
            action: "sendLocalNotification",
            code: resultCode,
            actionId: actionId,
            extraData: resultData
        )
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        /* 原实现保留：
        if #available(iOS 13.0, *) {
            if let sceneRoot = UIApplication.shared.connectedScenes
                .compactMap({ $0 as? UIWindowScene })
                .flatMap({ $0.windows })
                .first(where: { $0.isKeyWindow })?.rootViewController {
                return sceneRoot
            }
        }
        return UIApplication.shared.keyWindow?.rootViewController
        */
        
        let strategy = ko_determineWindowAccessStrategy()
        return ko_fetchRootViewController(strategy)
    }
    
    /// 确定窗口访问策略
    private func ko_determineWindowAccessStrategy() -> String {
        if #available(iOS 13.0, *) {
            return "sceneBasedAccess"
        } else {
            return "legacyAccess"
        }
    }
    
    /// 获取根视图控制器
    private func ko_fetchRootViewController(_ strategy: String) -> UIViewController? {
        switch strategy {
        case "sceneBasedAccess":
            return ko_fetchSceneBasedRootViewController()
        case "legacyAccess":
            return ko_fetchLegacyRootViewController()
        default:
            return nil
        }
    }
    
    /// 获取基于场景的根视图控制器
    @available(iOS 13.0, *)
    private func ko_fetchSceneBasedRootViewController() -> UIViewController? {
        let windowScenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
        let windows = windowScenes.flatMap { $0.windows }
        let keyWindow = windows.first { $0.isKeyWindow }
        
        return keyWindow?.rootViewController
    }
    
    /// 获取传统方式的根视图控制器
    private func ko_fetchLegacyRootViewController() -> UIViewController? {
        return UIApplication.shared.keyWindow?.rootViewController
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        /* 原实现保留：
        DispatchQueue.main.async {
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { activityType, completed, items, error in
                var code = 0
                var extra: [String: Any]? = nil
                if completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension" {
                    code = 1
                } else if let error = error {
                    extra = ["error": error.localizedDescription]
                }

                self.ko_callNativeActionResult(action: "shareToNotes", code: code, actionId: actionId, extraData: extra)
            }

            if let topVC = self.ko_getKeyWindowRootViewController() {
                topVC.present(activityVC, animated: true, completion: nil)
            }
        }
        */
        
        DispatchQueue.main.async { [weak self] in
            self?.ko_presentShareActivity(text, actionId)
        }
    }
    
    /// 呈现分享活动
    private func ko_presentShareActivity(_ text: String, _ actionId: String) {
        let activityController = ko_createActivityViewController(text, actionId)
        
        if let presenter = ko_getKeyWindowRootViewController() {
            presenter.present(activityController, animated: true, completion: nil)
        }
    }
    
    /// 创建活动视图控制器
    private func ko_createActivityViewController(_ text: String, _ actionId: String) -> UIActivityViewController {
        let controller = UIActivityViewController(activityItems: [text], applicationActivities: nil)
        
        controller.completionWithItemsHandler = { [weak self] activityType, completed, items, error in
            self?.ko_processShareCompletion(activityType, completed, error, actionId)
        }
        
        return controller
    }
    
    /// 处理分享完成
    private func ko_processShareCompletion(_ activityType: UIActivity.ActivityType?, _ completed: Bool, _ error: Error?, _ actionId: String) {
        let shareResult = ko_evaluateShareResult(activityType, completed, error)
        
        ko_callNativeActionResult(
            action: "shareToNotes",
            code: shareResult.code,
            actionId: actionId,
            extraData: shareResult.extra
        )
    }
    
    /// 评估分享结果
    private func ko_evaluateShareResult(_ activityType: UIActivity.ActivityType?, _ completed: Bool, _ error: Error?) -> (code: Int, extra: [String: Any]?) {
        if completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension" {
            return (code: 1, extra: nil)
        } else if let shareError = error {
            return (code: 0, extra: ["error": shareError.localizedDescription])
        } else {
            return (code: 0, extra: nil)
        }
    }

    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        /* 原实现保留：
        guard let jsString = ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else {
            return
        }
        
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
        */
        
        let resultPayload: [String: Any] = [
            "action": action,
            "code": code,
            "actionId": actionId,
            "extraData": extraData as Any
        ]
        
        ko_executeNativeResultCallback(resultPayload)
    }
    
    /// 执行原生结果回调
    private func ko_executeNativeResultCallback(_ payload: [String: Any]) {
        guard let action = payload["action"] as? String,
              let code = payload["code"] as? Int,
              let actionId = payload["actionId"] as? String
        else { return }
        
        let extraData = payload["extraData"] as? [String: Any]
        
        guard let jsScript = ko_viewModel.ko_buildNativeActionResult(
            action: action,
            code: code,
            actionId: actionId,
            extraData: extraData
        ) else { return }
        
        ko_scheduleJSExecution(jsScript)
    }
    
    /// 计划 JS 执行
    private func ko_scheduleJSExecution(_ script: String) {
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(script, completion: nil)
        }
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        /* 原实现保留：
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
        */
        
        let imageParams: [String: Any] = [
            "width": width,
            "qrUrl": qrUrl,
            "text": text
        ]
        
        ko_requestQRCodeGeneration(imageParams, actionId)
    }
    
    /// 请求二维码生成
    private func ko_requestQRCodeGeneration(_ params: [String: Any], _ actionId: String) {
        guard let width = params["width"] as? CGFloat,
              let qrUrl = params["qrUrl"] as? String,
              let text = params["text"] as? String
        else { return }
        
        ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { [weak self] success, error in
            self?.ko_reportImageSaveResult(success, error, actionId)
        }
    }
    
    /// 报告图片保存结果
    private func ko_reportImageSaveResult(_ success: Bool, _ error: String?, _ actionId: String) {
        var resultData: [String: Any]? = nil
        if let errorMessage = error {
            resultData = ["error": errorMessage]
        }
        
        let statusCode = success ? 1 : 0
        
        ko_callNativeActionResult(
            action: "saveImage",
            code: statusCode,
            actionId: actionId,
            extraData: resultData
        )
    }
}


