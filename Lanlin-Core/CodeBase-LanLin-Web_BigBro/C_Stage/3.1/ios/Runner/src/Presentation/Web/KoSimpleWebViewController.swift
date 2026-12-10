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
    private var ko_progressUpdateSource: DispatchSourceTimer?
    
    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(true)
        }
    }
    
    /// 设置简单WebView页面视图
    func ko_setupViews() {
        /* 原实现保留：
        navigationController?.setNavigationBarHidden(true, animated: false)
        
        let config = KoWebConfiguration.ko_config()

        let userContentController = WKUserContentController()
        userContentController.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
        config.userContentController = userContentController
        
        ko_webView = WKWebView(frame: .zero, configuration: config)
        ko_webView.layer.shouldRasterize = false
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        ko_webView.scrollView.delaysContentTouches = false
        ko_webView.scrollView.isScrollEnabled = true
        ko_webView.scrollView.keyboardDismissMode = .none
        ko_webView.allowsBackForwardNavigationGestures = false
        if let url = ko_url {
            ko_webView.load(URLRequest(url: url))
        }
        view.addSubview(ko_webView)
        if ko_prefersNavigationBarHidden {
            view.backgroundColor = .black
            ko_webView.snp.makeConstraints { make in
                make.top.equalTo(view.snp_topMargin)
                make.leading.trailing.bottom.equalToSuperview()
            }
        } else {
            view.backgroundColor = .white
            let backBtn = UIButton(type: .custom)
            backBtn.setTitle(" ← ", for: .normal)
            backBtn.setTitleColor(.black, for: .normal)
            backBtn.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
            backBtn.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
            view.addSubview(backBtn)
            backBtn.snp.makeConstraints { make in
                make.left.equalTo(8)
                make.top.equalTo(view.snp.topMargin)
                make.height.equalTo(44)
            }
            ko_webView.snp.makeConstraints { make in
                make.top.equalTo(backBtn.snp.bottom)
                make.leading.trailing.bottom.equalToSuperview()
            }
        }
        
        ko_webView.scrollView.panGestureRecognizer.require(toFail: self.navigationController!.interactivePopGestureRecognizer!)
        
        ko_setupProgressView()
        */
        
        navigationController?.setNavigationBarHidden(true, animated: false)
        
        let webConfig = KoWebConfiguration.ko_config()
        let scriptHandler = WKUserContentController()
        scriptHandler.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
        webConfig.userContentController = scriptHandler
        
        ko_webView = ko_buildWebViewInstance(webConfig)
        view.addSubview(ko_webView)
        
        let shouldHideBar = ko_prefersNavigationBarHidden
        if shouldHideBar {
            ko_applyFullScreenLayout()
        } else {
            ko_applyNavigationBarLayout()
        }
        
        ko_configureGestureInteraction()
        ko_setupProgressView()
    }
    
    /// 构建WebView实例
    private func ko_buildWebViewInstance(_ config: WKWebViewConfiguration) -> WKWebView {
        let webInstance = WKWebView(frame: .zero, configuration: config)
        webInstance.layer.shouldRasterize = false
        webInstance.navigationDelegate = self
        webInstance.uiDelegate = self
        
        let scrollConfig = webInstance.scrollView
        scrollConfig.delaysContentTouches = false
        scrollConfig.isScrollEnabled = true
        scrollConfig.keyboardDismissMode = .none
        
        webInstance.allowsBackForwardNavigationGestures = false
        
        if let targetURL = ko_url {
            let urlRequest = URLRequest(url: targetURL)
            webInstance.load(urlRequest)
        }
        
        return webInstance
    }
    
    /// 应用全屏布局
    private func ko_applyFullScreenLayout() {
        view.backgroundColor = .black
        ko_webView.snp.makeConstraints { maker in
            maker.top.equalTo(view.snp_topMargin)
            maker.leading.trailing.bottom.equalToSuperview()
        }
    }
    
    /// 应用带导航栏的布局
    private func ko_applyNavigationBarLayout() {
        view.backgroundColor = .white
        
        let backControl = ko_createBackButton()
        view.addSubview(backControl)
        
        backControl.snp.makeConstraints { maker in
            maker.left.equalTo(8)
            maker.top.equalTo(view.snp.topMargin)
            maker.height.equalTo(44)
        }
        
        ko_webView.snp.makeConstraints { maker in
            maker.top.equalTo(backControl.snp.bottom)
            maker.leading.trailing.bottom.equalToSuperview()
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
    
    /// 配置手势交互
    private func ko_configureGestureInteraction() {
        let panGesture = ko_webView.scrollView.panGestureRecognizer
        let navGesture = navigationController!.interactivePopGestureRecognizer!
        panGesture.require(toFail: navGesture)
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        /* 原实现保留：
        ko_progressView = UIProgressView(progressViewStyle: .bar)
        ko_progressView.progressTintColor = .systemBlue
        ko_progressView.trackTintColor = .clear
        ko_progressView.progress = 0.0
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        ko_progressView.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
        
        ko_startInitialProgress()

        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
        */
        
        let progressBar = UIProgressView(progressViewStyle: .bar)
        ko_progressView = progressBar
        
        ko_applyProgressBarStyling(progressBar)
        
        view.addSubview(progressBar)
        view.bringSubviewToFront(progressBar)
        
        ko_layoutProgressBar(progressBar)
        
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
        ko_startInitialProgress()
    }
    
    /// 应用进度条样式
    private func ko_applyProgressBarStyling(_ progressBar: UIProgressView) {
        progressBar.progressTintColor = .systemBlue
        progressBar.trackTintColor = .clear
        progressBar.progress = 0.0
    }
    
    /// 布局进度条
    private func ko_layoutProgressBar(_ progressBar: UIProgressView) {
        progressBar.snp.makeConstraints { maker in
            maker.top.equalTo(ko_webView)
            maker.leading.trailing.equalToSuperview()
            maker.height.equalTo(2)
        }
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
        /* 原实现保留：
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
        
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self = self else {
                timer.invalidate()
                return
            }
            
            guard let startTime = self.ko_initialProgressStartTime else {
                timer.invalidate()
                return
            }
            
            let elapsed = Date().timeIntervalSince(startTime)
            
            if elapsed >= 1.0 {
                if self.ko_progressView.progress < 0.2 {
                    self.ko_progressView.setProgress(0.2, animated: true)
                }
                self.ko_hasPassedInitialPhase = true
                timer.invalidate()
                self.ko_progressTimer = nil
            } else {
                let progress = Float(elapsed / 1.0) * 0.2
                if self.ko_progressView.progress < progress {
                    self.ko_progressView.setProgress(progress, animated: false)
                }
            }
        }
        */
        
        ko_cleanupProgressTimer()
        
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
        
        let timerSource = DispatchSource.makeTimerSource(queue: DispatchQueue.main)
        ko_progressUpdateSource = timerSource
        
        timerSource.schedule(deadline: .now(), repeating: 0.1)
        timerSource.setEventHandler { [weak self] in
            self?.ko_handleProgressTimerTick()
        }
        timerSource.resume()
    }
    
    /// 处理进度定时器触发
    private func ko_handleProgressTimerTick() {
        guard let startTime = ko_initialProgressStartTime else {
            ko_cleanupProgressTimer()
            return
        }
        
        let elapsedTime = Date().timeIntervalSince(startTime)
        
        if elapsedTime >= 1.0 {
            ko_finalizeInitialProgress()
        } else {
            ko_updateInitialPhaseProgress(elapsedTime)
        }
    }
    
    /// 完成初始进度阶段
    private func ko_finalizeInitialProgress() {
        let currentValue = ko_progressView.progress
        if currentValue < 0.2 {
            ko_progressView.setProgress(0.2, animated: true)
        }
        ko_hasPassedInitialPhase = true
        ko_cleanupProgressTimer()
    }
    
    /// 更新初始阶段进度
    private func ko_updateInitialPhaseProgress(_ elapsed: TimeInterval) {
        let targetProgress = Float(elapsed / 1.0) * 0.2
        let currentProgress = ko_progressView.progress
        
        if currentProgress < targetProgress {
            ko_progressView.setProgress(targetProgress, animated: false)
        }
    }
    
    /// 清理进度定时器
    private func ko_cleanupProgressTimer() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        
        ko_progressUpdateSource?.cancel()
        ko_progressUpdateSource = nil
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        /* 原实现保留：
        if ko_progressView.progress < newProgress {
            ko_progressView.setProgress(newProgress, animated: true)
        }
        */
        
        let shouldUpdate = ko_progressView.progress < newProgress
        if shouldUpdate {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }
    
    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        if keyPath == "estimatedProgress" {
            let progress = Float(ko_webView.estimatedProgress)
            
            if progress >= 1.0 {
                ko_hideProgressWorkItem?.cancel()
                
                ko_progressView.setProgress(1.0, animated: false)
                
                let workItem = DispatchWorkItem { [weak self] in
                    self?.ko_progressView.isHidden = true
                }
                ko_hideProgressWorkItem = workItem
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: workItem)
            } else {
                if ko_hasPassedInitialPhase {
                    ko_updateProgress(progress)
                } else {
                    let limitedProgress = min(progress, 0.3)
                    ko_updateProgress(limitedProgress)
                }
            }
        } else {
            super.observeValue(forKeyPath: keyPath, of: object, change: change, context: context)
        }
    }
    
    /// 处理返回按钮点击
    @objc func ko_onBack() {
        navigationController?.popViewController(animated: true)
    }
    
    deinit {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_progressUpdateSource?.cancel()
        ko_progressUpdateSource = nil
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_webView?.removeObserver(self, forKeyPath: "estimatedProgress")
        
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(false)
        }
    }
}

extension KoSimpleWebViewController: WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    public func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        
        ko_progressView.isHidden = false
        ko_progressView.progress = 0.0
        ko_startInitialProgress()
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    @available(iOS 15.0, *) public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }
    
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "newTppClose" {
            navigationController?.popViewController(animated: true)
        }
    }
}

class KoWebConfiguration {
    /// 创建WebView配置
    static func ko_config() -> WKWebViewConfiguration {
        /* 原实现保留：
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
        */
        
        let configuration = WKWebViewConfiguration()
        
        ko_setupProcessConfiguration(configuration)
        ko_setupJavaScriptConfiguration(configuration)
        ko_setupMediaConfiguration(configuration)
        ko_setupRenderingConfiguration(configuration)
        
        return configuration
    }
    
    /// 设置进程配置
    private static func ko_setupProcessConfiguration(_ config: WKWebViewConfiguration) {
        config.processPool = WKProcessPool()
        config.websiteDataStore = WKWebsiteDataStore.default()
    }
    
    /// 设置JavaScript配置
    private static func ko_setupJavaScriptConfiguration(_ config: WKWebViewConfiguration) {
        if #available(iOS 14.0, *) {
            let pagePrefs = WKWebpagePreferences()
            pagePrefs.allowsContentJavaScript = true
            config.defaultWebpagePreferences = pagePrefs
        } else {
            let prefs = WKPreferences()
            prefs.javaScriptEnabled = true
            config.preferences = prefs
        }
        
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
    }
    
    /// 设置媒体配置
    private static func ko_setupMediaConfiguration(_ config: WKWebViewConfiguration) {
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
    }
    
    /// 设置渲染配置
    private static func ko_setupRenderingConfiguration(_ config: WKWebViewConfiguration) {
        config.suppressesIncrementalRendering = false
    }
}
