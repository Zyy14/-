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
    
    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(true)
        }
    }
    
    /// 设置简单WebView页面视图
    func ko_setupViews() {
        let navController = navigationController
        navController?.setNavigationBarHidden(true, animated: false)
        
        let webConfig = ko_createWebViewConfiguration()
        ko_createAndConfigureWebView(config: webConfig)
        ko_setupWebViewLayout()
        ko_setupProgressView()
    }
    
    /// Create WebView configuration
    private func ko_createWebViewConfiguration() -> WKWebViewConfiguration {
        let baseConfig = KoWebConfiguration.ko_config()
        
        let contentController = WKUserContentController()
        let messageHandler = KoWeakScriptMessageHandler(delegate: self)
        contentController.add(messageHandler, name: "newTppClose")
        
        baseConfig.userContentController = contentController
        return baseConfig
    }
    
    /// Create and configure WebView
    private func ko_createAndConfigureWebView(config: WKWebViewConfiguration) {
        let webView = WKWebView(frame: .zero, configuration: config)
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        
        let scrollView = webView.scrollView
        scrollView.delaysContentTouches = false
        scrollView.isScrollEnabled = true
        scrollView.keyboardDismissMode = .none
        
        webView.allowsBackForwardNavigationGestures = false
        
        let urlToLoad = ko_url
        if urlToLoad != nil {
            let request = URLRequest(url: urlToLoad!)
            webView.load(request)
        }
        
        ko_webView = webView
        view.addSubview(webView)
    }
    
    /// Setup WebView layout
    private func ko_setupWebViewLayout() {
        let hidesNavBar = ko_prefersNavigationBarHidden
        
        if hidesNavBar {
            view.backgroundColor = .black
            ko_webView.snp.makeConstraints { make in
                make.top.equalTo(view.snp_topMargin)
                make.leading.trailing.bottom.equalToSuperview()
            }
        } else {
            view.backgroundColor = .white
            
            let backButton = UIButton(type: .custom)
            backButton.setTitle(" ← ", for: .normal)
            backButton.setTitleColor(.black, for: .normal)
            let labelFont = UIFont.systemFont(ofSize: 24, weight: .medium)
            backButton.titleLabel?.font = labelFont
            backButton.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
            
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
        
        let webScrollView = ko_webView.scrollView
        let panGesture = webScrollView.panGestureRecognizer
        let navController = navigationController!
        let popGesture = navController.interactivePopGestureRecognizer!
        panGesture.require(toFail: popGesture)
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        let progressBar = UIProgressView(progressViewStyle: .bar)
        progressBar.progressTintColor = .systemBlue
        progressBar.trackTintColor = .clear
        progressBar.progress = 0.0
        
        ko_progressView = progressBar
        view.addSubview(progressBar)
        view.bringSubviewToFront(progressBar)
        
        progressBar.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
        
        ko_startInitialProgress()
        
        let keyPath = "estimatedProgress"
        let options: NSKeyValueObservingOptions = [.new]
        ko_webView.addObserver(self, forKeyPath: keyPath, options: options, context: nil)
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
        let existingTimer = ko_progressTimer
        existingTimer?.invalidate()
        ko_progressTimer = nil
        
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
        
        ko_scheduleProgressTimer()
    }
    
    /// Schedule progress timer
    private func ko_scheduleProgressTimer() {
        let timerInterval = 0.1
        let timer = Timer.scheduledTimer(withTimeInterval: timerInterval, repeats: true) { [weak self] timer in
            guard let self = self else {
                timer.invalidate()
                return
            }
            
            self.ko_handleProgressTimerTick(timer: timer)
        }
        ko_progressTimer = timer
    }
    
    /// Handle progress timer tick
    private func ko_handleProgressTimerTick(timer: Timer) {
        let startTime = ko_initialProgressStartTime
        if startTime == nil {
            timer.invalidate()
            return
        }
        
        let currentTime = Date()
        let elapsedTime = currentTime.timeIntervalSince(startTime!)
        let completeDuration = 1.0
        let hasCompleted = (elapsedTime >= completeDuration)
        
        if hasCompleted {
            let currentProgress = ko_progressView.progress
            let targetProgress = 0.2 as Float
            let needsUpdate = (currentProgress < targetProgress)
            
            if needsUpdate {
                ko_progressView.setProgress(targetProgress, animated: true)
            }
            
            ko_hasPassedInitialPhase = true
            timer.invalidate()
            ko_progressTimer = nil
        } else {
            let ratio = elapsedTime / completeDuration
            let targetProgress = Float(ratio) * 0.2
            let currentProgress = ko_progressView.progress
            let shouldUpdate = (currentProgress < targetProgress)
            
            if shouldUpdate {
                ko_progressView.setProgress(targetProgress, animated: false)
            }
        }
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        let currentProgress = ko_progressView.progress
        let shouldUpdate = (currentProgress < newProgress)
        
        if shouldUpdate {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }
    
    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        let progressKeyPath = "estimatedProgress"
        let isProgressChange = (keyPath == progressKeyPath)
        
        if isProgressChange {
            ko_handleProgressChange()
        } else {
            super.observeValue(forKeyPath: keyPath, of: object, change: change, context: context)
        }
    }
    
    /// Handle progress change
    private func ko_handleProgressChange() {
        let estimatedProgress = ko_webView.estimatedProgress
        let progressValue = Float(estimatedProgress)
        let isComplete = (progressValue >= 1.0)
        
        if isComplete {
            let existingWorkItem = ko_hideProgressWorkItem
            existingWorkItem?.cancel()
            
            ko_progressView.setProgress(1.0, animated: false)
            
            let workItem = DispatchWorkItem { [weak self] in
                guard let self = self else { return }
                self.ko_progressView.isHidden = true
            }
            ko_hideProgressWorkItem = workItem
            
            let delay = 0.3
            let deadline = DispatchTime.now() + delay
            DispatchQueue.main.asyncAfter(deadline: deadline, execute: workItem)
        } else {
            let hasPassedInitial = ko_hasPassedInitialPhase
            
            if hasPassedInitial {
                ko_updateProgress(progressValue)
            } else {
                let maxInitialProgress = 0.3 as Float
                let limitedProgress = min(progressValue, maxInitialProgress)
                ko_updateProgress(limitedProgress)
            }
        }
    }
    
    /// 处理返回按钮点击
    @objc func ko_onBack() {
        navigationController?.popViewController(animated: true)
    }
    
    deinit {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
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
        let existingWorkItem = ko_hideProgressWorkItem
        existingWorkItem?.cancel()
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
        let messageName = message.name
        let closeMessageName = "newTppClose"
        let isCloseMessage = (messageName == closeMessageName)
        
        if isCloseMessage {
            navigationController?.popViewController(animated: true)
        }
    }
}

class KoWebConfiguration {
    
    /// 创建WebView配置
    static func ko_config() -> WKWebViewConfiguration {
        let config = WKWebViewConfiguration()
        config.processPool = WKProcessPool()
        config.websiteDataStore = WKWebsiteDataStore.default()
        
        ko_configureJavaScript(config: config)
        ko_configureMediaPlayback(config: config)
        
        return config
    }
    
    /// Configure JavaScript settings
    private static func ko_configureJavaScript(config: WKWebViewConfiguration) {
        if #available(iOS 14.0, *) {
            let webpagePrefs = WKWebpagePreferences()
            webpagePrefs.allowsContentJavaScript = true
            config.defaultWebpagePreferences = webpagePrefs
        } else {
            let prefs = WKPreferences()
            prefs.javaScriptEnabled = true
            config.preferences = prefs
        }
        
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
    }
    
    /// Configure media playback settings
    private static func ko_configureMediaPlayback(config: WKWebViewConfiguration) {
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        config.suppressesIncrementalRendering = false
    }
}
