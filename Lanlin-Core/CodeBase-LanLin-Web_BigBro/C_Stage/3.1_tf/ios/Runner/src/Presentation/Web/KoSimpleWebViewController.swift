//
//  KoSimpleWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/28.
//

import UIKit
@preconcurrency import WebKit

class KoSimpleWebViewController: KoBaseViewController {
    var ko_prefersNavigationBarHidden = false
    var ko_webView: WKWebView!
    var ko_url: URL?
    var ko_progressView: UIProgressView!
    private var ko_progressTimer: Timer?
    private var ko_initialProgressStartTime: Date?
    private var ko_hasPassedInitialPhase = false
    private var ko_hideProgressWorkItem: DispatchWorkItem?
    
    private lazy var ko_progressUpdateHandler: (Float) -> Void = { [weak self] progress in
        guard let self = self else { return }
        guard self.ko_progressView.progress < progress else { return }
        self.ko_progressView.setProgress(progress, animated: true)
    }
    
    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(true)
        }
    }
    
    /// 设置简单WebView页面视图
    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)
        
        ko_initializeWebView()
        ko_configureLayoutMode()
        ko_configureGestureConflict()
        ko_setupProgressView()
    }
    
    /// 初始化WebView
    private func ko_initializeWebView() {
        let webConfig = KoWebConfiguration.ko_config()
        let contentController = ko_createContentController()
        webConfig.userContentController = contentController
        
        ko_webView = WKWebView(frame: .zero, configuration: webConfig)
        ko_applyWebViewSettings()
        ko_loadInitialUrl()
        view.addSubview(ko_webView)
    }
    
    /// 创建内容控制器
    private func ko_createContentController() -> WKUserContentController {
        let controller = WKUserContentController()
        let messageHandler = KoWeakScriptMessageHandler(delegate: self)
        controller.add(messageHandler, name: "newTppClose")
        return controller
    }
    
    /// 应用WebView设置
    private func ko_applyWebViewSettings() {
        ko_webView.layer.shouldRasterize = false
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        ko_webView.scrollView.delaysContentTouches = false
        ko_webView.scrollView.isScrollEnabled = true
        ko_webView.scrollView.keyboardDismissMode = .none
        ko_webView.allowsBackForwardNavigationGestures = false
    }
    
    /// 加载初始URL
    private func ko_loadInitialUrl() {
        guard let targetUrl = ko_url else { return }
        let urlRequest = URLRequest(url: targetUrl)
        ko_webView.load(urlRequest)
    }
    
    /// 配置布局模式
    private func ko_configureLayoutMode() {
        let useHiddenNavBar = ko_prefersNavigationBarHidden
        
        guard useHiddenNavBar else {
            ko_setupVisibleNavBarLayout()
            return
        }
        
        ko_setupHiddenNavBarLayout()
    }
    
    /// 设置隐藏导航栏布局
    private func ko_setupHiddenNavBarLayout() {
        view.backgroundColor = .black
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(view.snp_topMargin)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }
    
    /// 设置显示导航栏布局
    private func ko_setupVisibleNavBarLayout() {
        view.backgroundColor = .white
        
        let backButton = ko_createBackButton()
        view.addSubview(backButton)
        backButton.snp.makeConstraints { make in
            make.left.equalTo(8)
            make.top.equalTo(view.snp.topMargin)
            make.height.equalTo(44)
        }
        
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(backButton.snp.bottom)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }
    
    /// 创建返回按钮
    private func ko_createBackButton() -> UIButton {
        let button = UIButton(type: .custom)
        button.setTitle(" ← ", for: .normal)
        button.setTitleColor(.black, for: .normal)
        button.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
        button.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
        return button
    }
    
    /// 配置手势冲突
    private func ko_configureGestureConflict() {
        guard let popGesture = navigationController?.interactivePopGestureRecognizer else { return }
        ko_webView.scrollView.panGestureRecognizer.require(toFail: popGesture)
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        ko_progressView = ko_createProgressView()
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        
        ko_applyProgressViewConstraints()
        ko_startInitialProgress()
        ko_registerProgressObserver()
    }
    
    /// 创建进度视图
    private func ko_createProgressView() -> UIProgressView {
        let progressBar = UIProgressView(progressViewStyle: .bar)
        progressBar.progressTintColor = .systemBlue
        progressBar.trackTintColor = .clear
        progressBar.progress = 0.0
        return progressBar
    }
    
    /// 应用进度视图约束
    private func ko_applyProgressViewConstraints() {
        ko_progressView.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
    }
    
    /// 注册进度观察者
    private func ko_registerProgressObserver() {
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
        ko_resetProgressState()
        ko_scheduleProgressTimer()
    }
    
    /// 重置进度状态
    private func ko_resetProgressState() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
    }
    
    /// 调度进度计时器
    private func ko_scheduleProgressTimer() {
        let timerHandler: (Timer) -> Void = { [weak self] timer in
            self?.ko_handleProgressTimerTick(timer: timer)
        }
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true, block: timerHandler)
    }
    
    /// 处理进度计时器触发
    private func ko_handleProgressTimerTick(timer: Timer) {
        guard let startTime = ko_initialProgressStartTime else {
            timer.invalidate()
            return
        }
        
        let elapsedTime = Date().timeIntervalSince(startTime)
        let initialPhaseComplete = elapsedTime >= 1.0
        
        guard !initialPhaseComplete else {
            ko_completeInitialPhase(timer: timer)
            return
        }
        
        let calculatedProgress = Float(elapsedTime) * 0.2
        ko_progressUpdateHandler(calculatedProgress)
    }
    
    /// 完成初始阶段
    private func ko_completeInitialPhase(timer: Timer) {
        ko_progressUpdateHandler(0.2)
        ko_hasPassedInitialPhase = true
        timer.invalidate()
        ko_progressTimer = nil
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        ko_progressUpdateHandler(newProgress)
    }
    
    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        let isProgressKeyPath = keyPath == "estimatedProgress"
        
        guard isProgressKeyPath else {
            super.observeValue(forKeyPath: keyPath, of: object, change: change, context: context)
            return
        }
        
        let currentProgress = Float(ko_webView.estimatedProgress)
        ko_handleProgressObservation(progress: currentProgress)
    }
    
    /// 处理进度观察
    private func ko_handleProgressObservation(progress: Float) {
        let isComplete = progress >= 1.0
        
        guard !isComplete else {
            ko_handleProgressComplete()
            return
        }
        
        ko_handleProgressUpdate(progress: progress)
    }
    
    /// 处理进度完成
    private func ko_handleProgressComplete() {
        ko_hideProgressWorkItem?.cancel()
        ko_progressView.setProgress(1.0, animated: false)
        
        let hideAction = DispatchWorkItem { [weak self] in
            self?.ko_progressView.isHidden = true
        }
        ko_hideProgressWorkItem = hideAction
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: hideAction)
    }
    
    /// 处理进度更新
    private func ko_handleProgressUpdate(progress: Float) {
        let effectiveProgress: Float
        
        if ko_hasPassedInitialPhase {
            effectiveProgress = progress
        } else {
            effectiveProgress = min(progress, 0.3)
        }
        
        ko_updateProgress(effectiveProgress)
    }
    
    /// 处理返回按钮点击
    @objc func ko_onBack() {
        navigationController?.popViewController(animated: true)
    }
    
    deinit {
        ko_cleanupResources()
        
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(false)
        }
    }
    
    /// 清理资源
    private func ko_cleanupResources() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_webView?.removeObserver(self, forKeyPath: "estimatedProgress")
    }
}

extension KoSimpleWebViewController: WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    public func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        ko_prepareForNavigation()
        ko_startInitialProgress()
    }
    
    /// 准备导航
    private func ko_prepareForNavigation() {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_progressView.isHidden = false
        ko_progressView.progress = 0.0
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    @available(iOS 15.0, *) public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }
    
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        let isCloseMessage = message.name == "newTppClose"
        guard isCloseMessage else { return }
        navigationController?.popViewController(animated: true)
    }
}

class KoWebConfiguration {
    /// 创建WebView配置
    static func ko_config() -> WKWebViewConfiguration {
        let config = WKWebViewConfiguration()
        config.processPool = WKProcessPool()
        config.websiteDataStore = WKWebsiteDataStore.default()
        if #available(iOS 14.0, *) {
            let webpagePreferences = WKWebpagePreferences()
            webpagePreferences.allowsContentJavaScript = true
            config.defaultWebpagePreferences = webpagePreferences
        } else {
            let preferences = WKPreferences()
            preferences.javaScriptEnabled = true
            config.preferences = preferences
        }
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        config.suppressesIncrementalRendering = false
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
        return config
    }
}
