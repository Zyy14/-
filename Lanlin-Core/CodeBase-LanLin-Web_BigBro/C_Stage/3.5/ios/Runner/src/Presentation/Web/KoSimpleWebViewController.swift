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
    private var ko_viewSetupPipeline: [() -> Void] = []
    private var ko_progressPhaseExecutor: ((Date, Timer) -> Void)?
    
    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(true)
        }
    }
    
    /// 设置简单WebView页面视图
    func ko_setupViews() {
        
        
        ko_viewSetupPipeline = [
            { [weak self] in
                self?.navigationController?.setNavigationBarHidden(true, animated: false)
            },
            { [weak self] in
                guard let self = self else { return }
                let config = KoWebConfiguration.ko_config()
                let userContentController = WKUserContentController()
                userContentController.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
                config.userContentController = userContentController
                self.ko_webView = self.ko_assembleWebView(config)
            },
            { [weak self] in
                guard let self = self else { return }
                self.ko_url.map { self.ko_webView.load(URLRequest(url: $0)) }
                self.view.addSubview(self.ko_webView)
            },
            { [weak self] in
                self?.ko_executeLayoutStrategy()
            },
            { [weak self] in
                guard let self = self else { return }
                self.ko_webView.scrollView.panGestureRecognizer.require(toFail: self.navigationController!.interactivePopGestureRecognizer!)
            },
            { [weak self] in
                self?.ko_setupProgressView()
            }
        ]
        
        ko_viewSetupPipeline.forEach { $0() }
    }
    
    /// 组装WebView实例
    private func ko_assembleWebView(_ config: WKWebViewConfiguration) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: config)
        let propertyActions: [(WKWebView) -> Void] = [
            { $0.layer.shouldRasterize = false },
            { [weak self] wv in wv.navigationDelegate = self },
            { [weak self] wv in wv.uiDelegate = self },
            { $0.scrollView.delaysContentTouches = false },
            { $0.scrollView.isScrollEnabled = true },
            { $0.scrollView.keyboardDismissMode = .none },
            { $0.allowsBackForwardNavigationGestures = false }
        ]
        propertyActions.forEach { $0(webView) }
        return webView
    }
    
    /// 执行布局策略
    private func ko_executeLayoutStrategy() {
        let layoutMap: [Bool: () -> Void] = [
            true: { [weak self] in
                guard let self = self else { return }
                self.view.backgroundColor = .black
                self.ko_webView.snp.makeConstraints { make in
                    make.top.equalTo(self.view.snp_topMargin)
                    make.leading.trailing.bottom.equalToSuperview()
                }
            },
            false: { [weak self] in
                guard let self = self else { return }
                self.view.backgroundColor = .white
                let backBtn = self.ko_fabricateBackButton()
                self.view.addSubview(backBtn)
                backBtn.snp.makeConstraints { make in
                    make.left.equalTo(8)
                    make.top.equalTo(self.view.snp.topMargin)
                    make.height.equalTo(44)
                }
                self.ko_webView.snp.makeConstraints { make in
                    make.top.equalTo(backBtn.snp.bottom)
                    make.leading.trailing.bottom.equalToSuperview()
                }
            }
        ]
        layoutMap[ko_prefersNavigationBarHidden]?()
    }
    
    /// 构造返回按钮
    private func ko_fabricateBackButton() -> UIButton {
        let backBtn = UIButton(type: .custom)
        backBtn.setTitle(" ← ", for: .normal)
        backBtn.setTitleColor(.black, for: .normal)
        backBtn.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
        backBtn.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
        return backBtn
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        
        
        let progressView = UIProgressView(progressViewStyle: .bar)
        
        let configActions: [(UIProgressView) -> Void] = [
            { $0.progressTintColor = .systemBlue },
            { $0.trackTintColor = .clear },
            { $0.progress = 0.0 }
        ]
        configActions.forEach { $0(progressView) }
        
        ko_progressView = progressView
        
        [view.addSubview(ko_progressView),
         view.bringSubviewToFront(ko_progressView)].forEach { _ in }
        
        ko_progressView.snp.makeConstraints { make in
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
        
        ko_progressPhaseExecutor = { [weak self] startTime, timer in
            guard let self = self else {
                timer.invalidate()
                return
            }
            
            let elapsed = Date().timeIntervalSince(startTime)
            let phaseHandlers: [Bool: () -> Void] = [
                true: {
                    let needsUpdate = self.ko_progressView.progress < 0.2
                    if needsUpdate {
                        self.ko_progressView.setProgress(0.2, animated: true)
                    }
                    self.ko_hasPassedInitialPhase = true
                    timer.invalidate()
                    self.ko_progressTimer = nil
                },
                false: {
                    let progress = Float(elapsed / 1.0) * 0.2
                    let needsUpdate = self.ko_progressView.progress < progress
                    if needsUpdate {
                        self.ko_progressView.setProgress(progress, animated: false)
                    }
                }
            ]
            phaseHandlers[elapsed >= 1.0]?()
        }
        
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self = self,
                  let startTime = self.ko_initialProgressStartTime,
                  let executor = self.ko_progressPhaseExecutor else {
                timer.invalidate()
                return
            }
            executor(startTime, timer)
        }
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        
        let shouldUpdate = ko_progressView.progress < newProgress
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
        
        
        return KoWebConfigBuilder()
            .ko_configureProcessPool()
            .ko_configureDataStore()
            .ko_configureJavaScript()
            .ko_configureMediaPlayback()
            .ko_build()
    }
}

class KoWebConfigBuilder {
    private var ko_configuration: WKWebViewConfiguration
    
    init() {
        ko_configuration = WKWebViewConfiguration()
    }
    
    /// 配置进程池
    func ko_configureProcessPool() -> KoWebConfigBuilder {
        ko_configuration.processPool = WKProcessPool()
        return self
    }
    
    /// 配置数据存储
    func ko_configureDataStore() -> KoWebConfigBuilder {
        ko_configuration.websiteDataStore = WKWebsiteDataStore.default()
        return self
    }
    
    /// 配置JavaScript支持
    func ko_configureJavaScript() -> KoWebConfigBuilder {
        if #available(iOS 14.0, *) {
            let webpagePreferences = WKWebpagePreferences()
            webpagePreferences.allowsContentJavaScript = true
            ko_configuration.defaultWebpagePreferences = webpagePreferences
        } else {
            let preferences = WKPreferences()
            preferences.javaScriptEnabled = true
            ko_configuration.preferences = preferences
        }
        return self
    }
    
    /// 配置媒体播放
    func ko_configureMediaPlayback() -> KoWebConfigBuilder {
        ko_configuration.allowsInlineMediaPlayback = true
        ko_configuration.mediaTypesRequiringUserActionForPlayback = []
        ko_configuration.suppressesIncrementalRendering = false
        ko_configuration.preferences.javaScriptCanOpenWindowsAutomatically = true
        return self
    }
    
    /// 构建最终配置
    func ko_build() -> WKWebViewConfiguration {
        return ko_configuration
    }
}
