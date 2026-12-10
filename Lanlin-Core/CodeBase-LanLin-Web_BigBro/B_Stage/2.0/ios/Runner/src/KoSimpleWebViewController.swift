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
        
        let webConfig = KoWebConfiguration.ko_config()
        let contentController = WKUserContentController()
        let handler = KoWeakScriptMessageHandler(delegate: self)
        contentController.add(handler, name: "newTppClose")
        webConfig.userContentController = contentController
        
        ko_webView = WKWebView(frame: .zero, configuration: webConfig)
        
        let webViewSetupActions: [(WKWebView) -> Void] = [
            { $0.layer.shouldRasterize = false },
            { $0.navigationDelegate = self },
            { $0.uiDelegate = self },
            { $0.scrollView.delaysContentTouches = false },
            { $0.scrollView.isScrollEnabled = true },
            { $0.scrollView.keyboardDismissMode = .none },
            { $0.allowsBackForwardNavigationGestures = false }
        ]
        
        webViewSetupActions.forEach { $0(ko_webView) }
        
        ko_url.map { URLRequest(url: $0) }.map { ko_webView.load($0) }
        
        view.addSubview(ko_webView)
        
        let isHidden = ko_prefersNavigationBarHidden
        let backgroundColor = isHidden ? UIColor.black : UIColor.white
        view.backgroundColor = backgroundColor
        
        if isHidden {
            ko_webView.snp.makeConstraints { make in
                make.top.equalTo(view.snp_topMargin)
                make.leading.trailing.bottom.equalToSuperview()
            }
        } else {
            let buttonConfig: (String, UIColor, UIFont, Selector) = (
                " ← ",
                UIColor.black,
                UIFont.systemFont(ofSize: 24, weight: .medium),
                #selector(ko_onBack)
            )
            
            let backButton = UIButton(type: .custom)
            backButton.setTitle(buttonConfig.0, for: .normal)
            backButton.setTitleColor(buttonConfig.1, for: .normal)
            backButton.titleLabel?.font = buttonConfig.2
            backButton.addTarget(self, action: buttonConfig.3, for: .touchUpInside)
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
        
        let panGesture = ko_webView.scrollView.panGestureRecognizer
        let popGesture = navigationController?.interactivePopGestureRecognizer
        popGesture.map { panGesture.require(toFail: $0) }
        
        ko_setupProgressView()
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
                
        let progressStyle = UIProgressView.Style.bar
        ko_progressView = UIProgressView(progressViewStyle: progressStyle)
        
        let progressConfigs: [(UIProgressView) -> Void] = [
            { $0.progressTintColor = UIColor.systemBlue },
            { $0.trackTintColor = UIColor.clear },
            { $0.progress = 0.0 }
        ]
        
        progressConfigs.forEach { $0(ko_progressView) }
        
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        
        ko_progressView.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
        
        ko_startInitialProgress()
        
        let observerKeyPath = "estimatedProgress"
        let observerOptions = NSKeyValueObservingOptions.new
        ko_webView.addObserver(self, forKeyPath: observerKeyPath, options: observerOptions, context: nil)
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
                
        let cleanupActions: [() -> Void] = [
            { [weak self] in self?.ko_progressTimer?.invalidate() },
            { [weak self] in self?.ko_progressTimer = nil }
        ]
        cleanupActions.forEach { $0() }
        
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
        
        let timerInterval = 0.1
        let maxDuration = 1.0
        let maxProgress: Float = 0.2
        
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: timerInterval, repeats: true) { [weak self] timer in
            guard let strongSelf = self else {
                timer.invalidate()
                return
            }
            
            guard let startTime = strongSelf.ko_initialProgressStartTime else {
                timer.invalidate()
                return
            }
            
            let currentTime = Date()
            let elapsed = currentTime.timeIntervalSince(startTime)
            let hasReachedMax = elapsed >= maxDuration
            
            if hasReachedMax {
                let currentProgress = strongSelf.ko_progressView.progress
                let shouldUpdate = currentProgress < maxProgress
                if shouldUpdate {
                    strongSelf.ko_progressView.setProgress(maxProgress, animated: true)
                }
                strongSelf.ko_hasPassedInitialPhase = true
                timer.invalidate()
                strongSelf.ko_progressTimer = nil
            } else {
                let progressRatio = Float(elapsed / maxDuration)
                let calculatedProgress = progressRatio * maxProgress
                let currentProgress = strongSelf.ko_progressView.progress
                let shouldUpdate = currentProgress < calculatedProgress
                if shouldUpdate {
                    strongSelf.ko_progressView.setProgress(calculatedProgress, animated: false)
                }
            }
        }
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
                
        let currentProgress = ko_progressView.progress
        let shouldUpdate = currentProgress < newProgress
        
        guard shouldUpdate else { return }
        
        ko_progressView.setProgress(newProgress, animated: true)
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
                
        let navController = navigationController
        let shouldAnimate = true
        navController?.popViewController(animated: shouldAnimate)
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
        webConfig.processPool = WKProcessPool()
        webConfig.websiteDataStore = WKWebsiteDataStore.default()
        
        let iosVersion = 14.0
        let currentVersion = ProcessInfo.processInfo.operatingSystemVersion.majorVersion
        let isIOS14OrLater = Double(currentVersion) >= iosVersion
        
        if isIOS14OrLater {
            let webpagePrefs = WKWebpagePreferences()
            if #available(iOS 14.0, *) {
                webpagePrefs.allowsContentJavaScript = true
            } else {
                // Fallback on earlier versions
            }
            webConfig.defaultWebpagePreferences = webpagePrefs
        } else {
            let webPrefs = WKPreferences()
            webPrefs.javaScriptEnabled = true
            webConfig.preferences = webPrefs
        }
        
        let configActions: [(WKWebViewConfiguration) -> Void] = [
            { $0.allowsInlineMediaPlayback = true },
            { $0.mediaTypesRequiringUserActionForPlayback = [] },
            { $0.suppressesIncrementalRendering = false },
            { $0.preferences.javaScriptCanOpenWindowsAutomatically = true }
        ]
        
        configActions.forEach { $0(webConfig) }
        
        return webConfig
    }
}
