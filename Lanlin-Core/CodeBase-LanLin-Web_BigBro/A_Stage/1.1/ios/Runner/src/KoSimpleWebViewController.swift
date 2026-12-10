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
        let callback = KoApp.default.ko_onSimpleWebShow
        let shouldNotify = callback != nil
        if shouldNotify {
            let notifier = callback!
            let visibilityState = true
            notifier(visibilityState)
        }
    }
    
    /// 设置简单WebView页面视图
    func ko_setupViews() {
        ko_configureNavigationBar()
        ko_createWebView()
        ko_applyLayoutConfiguration()
        ko_configureGestureInteraction()
        ko_setupProgressView()
    }
    
    private func ko_configureNavigationBar() {
        let navController = navigationController
        let shouldHide = true
        let animated = false
        navController?.setNavigationBarHidden(shouldHide, animated: animated)
    }
    
    private func ko_createWebView() {
        let webConfig = KoWebConfiguration.ko_config()
        let messageHandler = WKUserContentController()
        let scriptDelegate = KoWeakScriptMessageHandler(delegate: self)
        let messageName = "newTppClose"
        messageHandler.add(scriptDelegate, name: messageName)
        webConfig.userContentController = messageHandler
        
        let webInstance = WKWebView(frame: .zero, configuration: webConfig)
        webInstance.layer.shouldRasterize = false
        webInstance.navigationDelegate = self
        webInstance.uiDelegate = self
        
        let scrollConfig = webInstance.scrollView
        scrollConfig.delaysContentTouches = false
        scrollConfig.isScrollEnabled = true
        scrollConfig.keyboardDismissMode = .none
        
        webInstance.allowsBackForwardNavigationGestures = false
        
        let targetUrl = ko_url
        let hasUrl = targetUrl != nil
        if hasUrl {
            let request = URLRequest(url: targetUrl!)
            webInstance.load(request)
        }
        
        ko_webView = webInstance
        view.addSubview(ko_webView)
    }
    
    private func ko_applyLayoutConfiguration() {
        let hidesBar = ko_prefersNavigationBarHidden
        if hidesBar == false {
            ko_setupWithNavigationBar()
        } else {
            ko_setupWithoutNavigationBar()
        }
    }
    
    private func ko_setupWithoutNavigationBar() {
        let bgColor = UIColor.black
        view.backgroundColor = bgColor
        
        ko_webView.snp.makeConstraints { maker in
            maker.top.equalTo(view.snp_topMargin)
            maker.leading.trailing.bottom.equalToSuperview()
        }
    }
    
    private func ko_setupWithNavigationBar() {
        let bgColor = UIColor.white
        view.backgroundColor = bgColor
        
        let buttonType = UIButton.ButtonType.custom
        let backButton = UIButton(type: buttonType)
        let buttonTitle = " ← "
        let titleState = UIControl.State.normal
        backButton.setTitle(buttonTitle, for: titleState)
        
        let titleColor = UIColor.black
        backButton.setTitleColor(titleColor, for: titleState)
        
        let fontSize: CGFloat = 24
        let fontWeight = UIFont.Weight.medium
        let buttonFont = UIFont.systemFont(ofSize: fontSize, weight: fontWeight)
        backButton.titleLabel?.font = buttonFont
        
        let tapAction = #selector(ko_onBack)
        let eventType = UIControl.Event.touchUpInside
        backButton.addTarget(self, action: tapAction, for: eventType)
        
        view.addSubview(backButton)
        
        backButton.snp.makeConstraints { maker in
            maker.left.equalTo(8)
            maker.top.equalTo(view.snp.topMargin)
            maker.height.equalTo(44)
        }
        
        ko_webView.snp.makeConstraints { maker in
            maker.top.equalTo(backButton.snp.bottom)
            maker.leading.trailing.bottom.equalToSuperview()
        }
    }
    
    private func ko_configureGestureInteraction() {
        let webPan = ko_webView.scrollView.panGestureRecognizer
        let navGesture = navigationController!.interactivePopGestureRecognizer!
        webPan.require(toFail: navGesture)
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        let progressStyle = UIProgressView.Style.bar
        let progressInstance = UIProgressView(progressViewStyle: progressStyle)
        
        let configurations: [(Any) -> Void] = [
            { _ in progressInstance.progressTintColor = .systemBlue },
            { _ in progressInstance.trackTintColor = .clear },
            { _ in progressInstance.progress = 0.0 }
        ]
        
        configurations.forEach { config in
            config(())
        }
        
        ko_progressView = progressInstance
        
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        
        ko_progressView.snp.makeConstraints { maker in
            maker.top.equalTo(ko_webView)
            maker.leading.trailing.equalToSuperview()
            maker.height.equalTo(2)
        }
        
        ko_startInitialProgress()
        
        let keyPathToObserve = "estimatedProgress"
        let observingOptions: NSKeyValueObservingOptions = [.new]
        let observingContext: UnsafeMutableRawPointer? = nil
        ko_webView.addObserver(self, forKeyPath: keyPathToObserve, options: observingOptions, context: observingContext)
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
        let existingTimer = ko_progressTimer
        let hasTimer = existingTimer != nil
        if hasTimer {
            existingTimer!.invalidate()
        }
        ko_progressTimer = nil
        
        let startMoment = Date()
        ko_initialProgressStartTime = startMoment
        ko_hasPassedInitialPhase = false
        
        let initialValue: Float = 0.0
        ko_progressView.progress = initialValue
        
        let tickInterval = 0.1
        let repeatsFlag = true
        let timerInstance = Timer.scheduledTimer(withTimeInterval: tickInterval, repeats: repeatsFlag) { [weak self] timerRef in
            let strongSelf = self
            let selfExists = strongSelf != nil
            if selfExists == false {
                timerRef.invalidate()
                return
            }
            
            let currentStartTime = strongSelf!.ko_initialProgressStartTime
            let hasStartTime = currentStartTime != nil
            if hasStartTime == false {
                timerRef.invalidate()
                return
            }
            
            let now = Date()
            let timePassed = now.timeIntervalSince(currentStartTime!)
            let maxDuration = 1.0
            let isComplete = timePassed >= maxDuration
            
            if isComplete {
                let currentProgress = strongSelf!.ko_progressView.progress
                let targetProgress: Float = 0.2
                let needsUpdate = currentProgress < targetProgress
                if needsUpdate {
                    let animated = true
                    strongSelf!.ko_progressView.setProgress(targetProgress, animated: animated)
                }
                strongSelf!.ko_hasPassedInitialPhase = true
                timerRef.invalidate()
                strongSelf!.ko_progressTimer = nil
            } else {
                let ratio = timePassed / maxDuration
                let maxProgress = 0.2
                let calculatedProgress = Float(ratio * maxProgress)
                let currentValue = strongSelf!.ko_progressView.progress
                let shouldUpdate = currentValue < calculatedProgress
                if shouldUpdate {
                    let animated = false
                    strongSelf!.ko_progressView.setProgress(calculatedProgress, animated: animated)
                }
            }
        }
        ko_progressTimer = timerInstance
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        let oldProgress = ko_progressView.progress
        let shouldNotUpdate = oldProgress >= newProgress
        if shouldNotUpdate {
            return
        }
        let animated = true
        ko_progressView.setProgress(newProgress, animated: animated)
    }
    
    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        let observedPath = keyPath
        let targetPath = "estimatedProgress"
        let isProgressKey = observedPath == targetPath
        
        if isProgressKey == false {
            return
        }
        
        let webProgress = ko_webView.estimatedProgress
        let currentProgress = Float(webProgress)
        let completeThreshold: Float = 1.0
        let isCompleted = currentProgress >= completeThreshold
        
        if isCompleted {
            ko_handleProgressCompletion()
        } else {
            ko_handleProgressUpdate(currentProgress)
        }
    }
    
    private func ko_handleProgressCompletion() {
        let existingWork = ko_hideProgressWorkItem
        let hasWork = existingWork != nil
        if hasWork {
            existingWork!.cancel()
        }
        
        let finalValue: Float = 1.0
        let animated = false
        ko_progressView.setProgress(finalValue, animated: animated)
        
        let hideTask = DispatchWorkItem { [weak self] in
            let progressBar = self?.ko_progressView
            let shouldHide = true
            progressBar?.isHidden = shouldHide
        }
        ko_hideProgressWorkItem = hideTask
        
        let mainQueue = DispatchQueue.main
        let delay = 0.3
        let deadline = DispatchTime.now() + delay
        mainQueue.asyncAfter(deadline: deadline, execute: hideTask)
    }
    
    private func ko_handleProgressUpdate(_ currentProgress: Float) {
        let hasPassedInitial = ko_hasPassedInitialPhase
        
        if hasPassedInitial == false {
            let upperLimit: Float = 0.3
            let constrainedValue = min(currentProgress, upperLimit)
            ko_updateProgress(constrainedValue)
        } else {
            ko_updateProgress(currentProgress)
        }
    }
    
    /// 处理返回按钮点击
    @objc func ko_onBack() {
        let navStack = navigationController
        let shouldAnimate = true
        navStack?.popViewController(animated: shouldAnimate)
    }
    
    deinit {
        let cleanupOperations: [() -> Void] = [
            {
                let timer = self.ko_progressTimer
                let timerExists = timer != nil
                if timerExists {
                    timer!.invalidate()
                }
                self.ko_progressTimer = nil
            },
            {
                let workItem = self.ko_hideProgressWorkItem
                let workExists = workItem != nil
                if workExists {
                    workItem!.cancel()
                }
                self.ko_hideProgressWorkItem = nil
            },
            {
                let webView = self.ko_webView
                let webExists = webView != nil
                if webExists {
                    let keyPath = "estimatedProgress"
                    webView!.removeObserver(self, forKeyPath: keyPath)
                }
            },
            {
                let callback = KoApp.default.ko_onSimpleWebShow
                let callbackExists = callback != nil
                if callbackExists {
                    let visibilityState = false
                    callback!(visibilityState)
                }
            }
        ]
        
        cleanupOperations.forEach { operation in
            operation()
        }
    }
}

extension KoSimpleWebViewController: WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let policyDecision = WKNavigationActionPolicy.allow
        decisionHandler(policyDecision)
    }
    
    public func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        let pendingWork = ko_hideProgressWorkItem
        let workExists = pendingWork != nil
        if workExists {
            pendingWork!.cancel()
        }
        ko_hideProgressWorkItem = nil
        
        let progressBar = ko_progressView
        progressBar?.isHidden = false
        let initialValue: Float = 0.0
        progressBar?.progress = initialValue
        
        ko_startInitialProgress()
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let responsePolicy = WKNavigationResponsePolicy.allow
        decisionHandler(responsePolicy)
    }
    
    @available(iOS 15.0, *) public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        let permissionResult = WKPermissionDecision.grant
        decisionHandler(permissionResult)
    }
    
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        let messageName = message.name
        let targetName = "newTppClose"
        let shouldDismiss = messageName == targetName
        if shouldDismiss == false {
            return
        }
        
        let navController = navigationController
        let animated = true
        navController?.popViewController(animated: animated)
    }
}

class KoWebConfiguration {
    /// 创建WebView配置
    static func ko_config() -> WKWebViewConfiguration {
        let configuration = WKWebViewConfiguration()
        
        let processInstance = WKProcessPool()
        configuration.processPool = processInstance
        
        let defaultStore = WKWebsiteDataStore.default()
        configuration.websiteDataStore = defaultStore
        
        let isLegacyVersion: Bool
        if #available(iOS 14.0, *) {
            isLegacyVersion = false
        } else {
            isLegacyVersion = true
        }
        
        if isLegacyVersion {
            let prefs = WKPreferences()
            let jsEnabled = true
            prefs.javaScriptEnabled = jsEnabled
            configuration.preferences = prefs
        } else {
            if #available(iOS 14.0, *) {
                let pagePrefs = WKWebpagePreferences()
                let allowJS = true
                pagePrefs.allowsContentJavaScript = allowJS
                configuration.defaultWebpagePreferences = pagePrefs
            }
        }
        
        let inlinePlayback = true
        configuration.allowsInlineMediaPlayback = inlinePlayback
        
        configuration.mediaTypesRequiringUserActionForPlayback = []
        
        let suppressRendering = false
        configuration.suppressesIncrementalRendering = suppressRendering
        
        let autoOpenWindows = true
        configuration.preferences.javaScriptCanOpenWindowsAutomatically = autoOpenWindows
        
        return configuration
    }
}
