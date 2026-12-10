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
        if let navController = navigationController {
            let hideBar = true
            let noAnimation = false
            navController.setNavigationBarHidden(hideBar, animated: noAnimation)
        }
        
        let webConfiguration = KoWebConfiguration.ko_config()
        let contentController = WKUserContentController()
        let weakHandler = KoWeakScriptMessageHandler(delegate: self)
        contentController.add(weakHandler, name: "newTppClose")
        webConfiguration.userContentController = contentController
        
        let webInstance = WKWebView(frame: .zero, configuration: webConfiguration)
        let shouldRasterize = false
        webInstance.layer.shouldRasterize = shouldRasterize
        webInstance.navigationDelegate = self
        webInstance.uiDelegate = self
        
        let scrollViewRef = webInstance.scrollView
        let delayTouches = false
        scrollViewRef.delaysContentTouches = delayTouches
        let scrollEnabled = true
        scrollViewRef.isScrollEnabled = scrollEnabled
        let dismissMode = UIScrollView.KeyboardDismissMode.none
        scrollViewRef.keyboardDismissMode = dismissMode
        
        let allowsGesture = false
        webInstance.allowsBackForwardNavigationGestures = allowsGesture
        
        ko_webView = webInstance
        
        guard let targetURL = ko_url else {
            view.addSubview(ko_webView)
            ko_applyLayoutConstraints()
            return
        }
        
        let request = URLRequest(url: targetURL)
        ko_webView.load(request)
        view.addSubview(ko_webView)
        ko_applyLayoutConstraints()
    }
    
    /// 应用布局约束
    private func ko_applyLayoutConstraints() {
        switch ko_prefersNavigationBarHidden {
        case true:
            view.backgroundColor = .black
            ko_webView.snp.makeConstraints { make in
                make.top.equalTo(view.snp_topMargin)
                make.leading.trailing.bottom.equalToSuperview()
            }
        case false:
            view.backgroundColor = .white
            
            let backControl = UIButton(type: .custom)
            backControl.setTitle(" ← ", for: .normal)
            backControl.setTitleColor(.black, for: .normal)
            backControl.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
            backControl.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
            
            view.addSubview(backControl)
            backControl.snp.makeConstraints { make in
                make.left.equalTo(8)
                make.top.equalTo(view.snp.topMargin)
                make.height.equalTo(44)
            }
            
            ko_webView.snp.makeConstraints { make in
                make.top.equalTo(backControl.snp.bottom)
                make.leading.trailing.bottom.equalToSuperview()
            }
        }
        
        guard let navController = navigationController,
              let popRecognizer = navController.interactivePopGestureRecognizer else {
            ko_setupProgressView()
            return
        }
        
        let panRecognizer = ko_webView.scrollView.panGestureRecognizer
        panRecognizer.require(toFail: popRecognizer)
        
        ko_setupProgressView()
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        let progressIndicator = UIProgressView(progressViewStyle: .bar)
        
        let progressColor = UIColor.systemBlue
        progressIndicator.progressTintColor = progressColor
        let trackColor = UIColor.clear
        progressIndicator.trackTintColor = trackColor
        
        let initialValue: Float = 0.0
        progressIndicator.progress = initialValue
        ko_progressView = progressIndicator
        
        let parentView = view
        parentView?.addSubview(ko_progressView)
        parentView?.bringSubviewToFront(ko_progressView)
        
        ko_progressView.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
        
        let keyPathString = "estimatedProgress"
        let observeOptions: NSKeyValueObservingOptions = [.new]
        let observeContext: UnsafeMutableRawPointer? = nil
        ko_webView.addObserver(self, forKeyPath: keyPathString, options: observeOptions, context: observeContext)
        
        ko_startInitialProgress()
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
        let timerCleanup: () -> Void = { [weak self] in
            guard let self = self, let activeTimer = self.ko_progressTimer else { return }
            activeTimer.invalidate()
            self.ko_progressTimer = nil
        }
        timerCleanup()
        
        defer {
            let updateInterval: TimeInterval = 0.1
            let shouldRepeat = true
            let maxPhaseTime: TimeInterval = 1.0
            let maxInitialProgress: Float = 0.2
            
            let timerBlock: (Timer) -> Void = { [weak self] timerRef in
                guard let self = self else {
                    timerRef.invalidate()
                    return
                }
                
                guard let beginTime = self.ko_initialProgressStartTime else {
                    timerRef.invalidate()
                    return
                }
                
                let nowMoment = Date()
                let timeElapsed = nowMoment.timeIntervalSince(beginTime)
                let isPhaseComplete = (timeElapsed >= maxPhaseTime)
                
                switch isPhaseComplete {
                case true:
                    let progressNow = self.ko_progressView.progress
                    let needsUpdate = (progressNow < maxInitialProgress)
                    if needsUpdate {
                        self.ko_progressView.setProgress(maxInitialProgress, animated: true)
                    }
                    self.ko_hasPassedInitialPhase = true
                    timerRef.invalidate()
                    self.ko_progressTimer = nil
                case false:
                    let ratio = timeElapsed / maxPhaseTime
                    let progressValue = Float(ratio) * maxInitialProgress
                    let progressNow = self.ko_progressView.progress
                    let shouldApply = (progressNow < progressValue)
                    if shouldApply {
                        let noAnimation = false
                        self.ko_progressView.setProgress(progressValue, animated: noAnimation)
                    }
                }
            }
            
            ko_progressTimer = Timer.scheduledTimer(withTimeInterval: updateInterval, repeats: shouldRepeat, block: timerBlock)
        }
        
        let nowTime = Date()
        ko_initialProgressStartTime = nowTime
        ko_hasPassedInitialPhase = false
        
        let resetValue: Float = 0.0
        ko_progressView.progress = resetValue
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        let progressNow = ko_progressView.progress
        let shouldUpdate = (progressNow < newProgress)
        
        switch shouldUpdate {
        case true:
            let withAnimation = true
            ko_progressView.setProgress(newProgress, animated: withAnimation)
        case false:
            break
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
        guard let navController = navigationController else { return }
        let useAnimation = true
        let poppedVC = navController.popViewController(animated: useAnimation)
        
        if poppedVC == nil {
            return
        }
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
        // 取消之前的隐藏任务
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
        let webConfig = WKWebViewConfiguration()
        let processInstance = WKProcessPool()
        webConfig.processPool = processInstance
        
        let dataStore = WKWebsiteDataStore.default()
        webConfig.websiteDataStore = dataStore
        
        let jsSettings: () -> Void = {
            if #available(iOS 14.0, *) {
                let pageSettings = WKWebpagePreferences()
                let jsEnabled = true
                pageSettings.allowsContentJavaScript = jsEnabled
                webConfig.defaultWebpagePreferences = pageSettings
            } else {
                let oldPrefs = WKPreferences()
                oldPrefs.javaScriptEnabled = true
                webConfig.preferences = oldPrefs
            }
        }
        jsSettings()
        
        let allowInline = true
        webConfig.allowsInlineMediaPlayback = allowInline
        let suppressRendering = false
        webConfig.suppressesIncrementalRendering = suppressRendering
        
        let noUserAction: WKAudiovisualMediaTypes = []
        webConfig.mediaTypesRequiringUserActionForPlayback = noUserAction
        
        let prefsRef = webConfig.preferences
        let canOpenWindow = true
        prefsRef.javaScriptCanOpenWindowsAutomatically = canOpenWindow
        
        return webConfig
    }
}
