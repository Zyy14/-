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
        ko_notifySimpleWebVisible(isVisible: true)
    }
    
    /// 设置简单WebView页面视图
    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)
        
        let config = KoWebConfiguration.ko_config()
        ko_attachUserContentController(to: config)
        
        ko_webView = ko_buildWebView(configuration: config)
        ko_configureWebView()
        ko_loadInitialRequestIfNeeded()
        ko_addWebViewAndLayout()
        ko_linkPanGestureToNavigation()
        ko_setupProgressView()
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        let bar = UIProgressView(progressViewStyle: .bar)
        bar.progressTintColor = .systemBlue
        bar.trackTintColor = .clear
        bar.progress = 0.0
        ko_progressView = bar
        
        view.addSubview(bar)
        view.bringSubviewToFront(bar)
        bar.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
        
        ko_startInitialProgress()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
        
        ko_progressTimer = ko_makeInitialProgressTimer()
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        guard ko_progressView.progress < newProgress else {
            return
        }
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
        navigationController?.popViewController(animated: true)
    }
    
    deinit {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_webView?.removeObserver(self, forKeyPath: "estimatedProgress")
        ko_notifySimpleWebVisible(isVisible: false)
    }

    private func ko_attachUserContentController(to configuration: WKWebViewConfiguration) {
        let controller = WKUserContentController()
        controller.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
        configuration.userContentController = controller
    }

    private func ko_buildWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        let web = WKWebView(frame: .zero, configuration: configuration)
        return web
    }

    private func ko_configureWebView() {
        ko_webView.layer.shouldRasterize = false
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        let scrollView = ko_webView.scrollView
        scrollView.delaysContentTouches = false
        scrollView.isScrollEnabled = true
        scrollView.keyboardDismissMode = .none
        ko_webView.allowsBackForwardNavigationGestures = false
    }

    private func ko_loadInitialRequestIfNeeded() {
        guard let url = ko_url else {
            return
        }
        let request = URLRequest(url: url)
        ko_webView.load(request)
    }

    private func ko_addWebViewAndLayout() {
        view.addSubview(ko_webView)
        if ko_prefersNavigationBarHidden {
            ko_layoutWebViewFullScreen()
        } else {
            ko_layoutWebViewWithBackButton()
        }
    }

    private func ko_layoutWebViewFullScreen() {
        view.backgroundColor = .black
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(view.snp_topMargin)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }

    private func ko_layoutWebViewWithBackButton() {
        view.backgroundColor = .white
        let backButton = UIButton(type: .custom)
        backButton.setTitle(" ← ", for: .normal)
        backButton.setTitleColor(.black, for: .normal)
        backButton.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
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

    private func ko_linkPanGestureToNavigation() {
        if let gesture = navigationController?.interactivePopGestureRecognizer {
            ko_webView.scrollView.panGestureRecognizer.require(toFail: gesture)
        }
    }

    private func ko_makeInitialProgressTimer() -> Timer {
        let timer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] scheduledTimer in
            self?.ko_handleInitialProgressTick(timer: scheduledTimer)
        }
        return timer
    }

    private func ko_handleInitialProgressTick(timer: Timer) {
        guard let startTime = ko_initialProgressStartTime else {
            timer.invalidate()
            return
        }
        let elapsed = Date().timeIntervalSince(startTime)
        if elapsed >= 1.0 {
            if ko_progressView.progress < 0.2 {
                ko_progressView.setProgress(0.2, animated: true)
            }
            ko_hasPassedInitialPhase = true
            timer.invalidate()
            ko_progressTimer = nil
        } else {
            let progress = Float(elapsed / 1.0) * 0.2
            if ko_progressView.progress < progress {
                ko_progressView.setProgress(progress, animated: false)
            }
        }
    }

    private func ko_notifySimpleWebVisible(isVisible: Bool) {
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(isVisible)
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
        let config = WKWebViewConfiguration()
        ko_applyCoreProcessSettings(configuration: config)
        ko_applyContentPreferences(configuration: config)
        ko_applyMediaSettings(configuration: config)
        ko_applyWindowSettings(configuration: config)
        return config
    }

    private static func ko_applyCoreProcessSettings(configuration: WKWebViewConfiguration) {
        configuration.processPool = WKProcessPool()
        configuration.websiteDataStore = WKWebsiteDataStore.default()
    }

    private static func ko_applyContentPreferences(configuration: WKWebViewConfiguration) {
        if #available(iOS 14.0, *) {
            let webpagePreferences = WKWebpagePreferences()
            webpagePreferences.allowsContentJavaScript = true
            configuration.defaultWebpagePreferences = webpagePreferences
        } else {
            let preferences = WKPreferences()
            preferences.javaScriptEnabled = true
            configuration.preferences = preferences
        }
    }

    private static func ko_applyMediaSettings(configuration: WKWebViewConfiguration) {
        configuration.allowsInlineMediaPlayback = true
        configuration.mediaTypesRequiringUserActionForPlayback = []
    }

    private static func ko_applyWindowSettings(configuration: WKWebViewConfiguration) {
        configuration.suppressesIncrementalRendering = false
        configuration.preferences.javaScriptCanOpenWindowsAutomatically = true
    }
}
