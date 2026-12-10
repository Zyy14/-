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
    
    private lazy var ko_progressManager: KoSimpleWebViewControllerProgressManager = {
        return KoSimpleWebViewControllerProgressManager(viewController: self)
    }()
    
    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(true)
        }
    }
    
    /// 设置简单WebView页面视图
    func ko_setupViews() {
        ko_configureNavigationBar()
        ko_createWebView()
        ko_setupWebViewLayout()
        ko_configureGestureRecognizer()
        ko_setupProgressView()
    }
    
    /// 配置导航栏
    private func ko_configureNavigationBar() {
        let shouldHide = true
        let animated = false
        navigationController?.setNavigationBarHidden(shouldHide, animated: animated)
    }
    
    /// 创建WebView
    private func ko_createWebView() {
        let config = KoWebConfiguration.ko_config()
        let controller = WKUserContentController()
        let messageName = "newTppClose"
        let handler = KoWeakScriptMessageHandler(delegate: self)
        controller.add(handler, name: messageName)
        config.userContentController = controller
        
        let frame = CGRect.zero
        ko_webView = WKWebView(frame: frame, configuration: config)
        
        ko_applyWebViewConfiguration()
        ko_loadInitialURL()
    }
    
    /// 应用WebView配置
    private func ko_applyWebViewConfiguration() {
        let shouldRasterize = false
        ko_webView.layer.shouldRasterize = shouldRasterize
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        
        let scrollView = ko_webView.scrollView
        scrollView.delaysContentTouches = false
        scrollView.isScrollEnabled = true
        scrollView.keyboardDismissMode = .none
        
        let allowsGesture = false
        ko_webView.allowsBackForwardNavigationGestures = allowsGesture
    }
    
    /// 加载初始URL
    private func ko_loadInitialURL() {
        guard let targetURL = ko_url else { return }
        let request = URLRequest(url: targetURL)
        ko_webView.load(request)
    }
    
    /// 设置WebView布局
    private func ko_setupWebViewLayout() {
        view.addSubview(ko_webView)
        
        if ko_prefersNavigationBarHidden {
            ko_applyFullscreenLayout()
        } else {
            ko_applyNormalLayout()
        }
    }
    
    /// 应用全屏布局
    private func ko_applyFullscreenLayout() {
        let bgColor = UIColor.black
        view.backgroundColor = bgColor
        
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(view.snp_topMargin)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }
    
    /// 应用正常布局
    private func ko_applyNormalLayout() {
        let bgColor = UIColor.white
        view.backgroundColor = bgColor
        
        let backButton = ko_createBackButton()
        view.addSubview(backButton)
        
        let leftPadding = 8
        let buttonHeight = 44
        backButton.snp.makeConstraints { make in
            make.left.equalTo(leftPadding)
            make.top.equalTo(view.snp.topMargin)
            make.height.equalTo(buttonHeight)
        }
        
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(backButton.snp.bottom)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }
    
    /// 创建返回按钮
    private func ko_createBackButton() -> UIButton {
        let btnType = UIButton.ButtonType.custom
        let btn = UIButton(type: btnType)
        let title = " ← "
        let titleColor = UIColor.black
        let fontSize: CGFloat = 24
        let fontWeight = UIFont.Weight.medium
        
        btn.setTitle(title, for: .normal)
        btn.setTitleColor(titleColor, for: .normal)
        btn.titleLabel?.font = .systemFont(ofSize: fontSize, weight: fontWeight)
        btn.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
        
        return btn
    }
    
    /// 配置手势识别器
    private func ko_configureGestureRecognizer() {
        let panGesture = ko_webView.scrollView.panGestureRecognizer
        guard let navController = navigationController else { return }
        guard let popGesture = navController.interactivePopGestureRecognizer else { return }
        panGesture.require(toFail: popGesture)
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        ko_progressManager.ko_setupProgressView()
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
        ko_progressManager.ko_startInitialProgress()
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        ko_progressManager.ko_updateProgress(newProgress)
    }
    
    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        let progressKeyPath = "estimatedProgress"
        let isProgressKey = keyPath == progressKeyPath
        
        if isProgressKey {
            ko_progressManager.ko_handleProgressChange()
        } else {
            super.observeValue(forKeyPath: keyPath, of: object, change: change, context: context)
        }
    }
    
    /// 处理返回按钮点击
    @objc func ko_onBack() {
        let animated = true
        let actions = [navigationController?.popViewController(animated: animated)]
        let _ = actions.compactMap { $0 }
    }
    
    deinit {
        ko_webView?.removeObserver(self, forKeyPath: "estimatedProgress")
        
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(false)
        }
    }
}

extension KoSimpleWebViewController: WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let policy = WKNavigationActionPolicy.allow
        let handler = decisionHandler
        handler(policy)
    }
    
    public func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        ko_progressManager.ko_cancelPendingHide()
        ko_progressManager.ko_resetProgressDisplay()
        ko_progressManager.ko_startInitialProgress()
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let policy = WKNavigationResponsePolicy.allow
        let decisions = [policy]
        decisions.forEach { decisionHandler($0) }
    }
    
    @available(iOS 15.0, *) public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        let permission = WKPermissionDecision.grant
        let handlers = [decisionHandler]
        handlers.forEach { $0(permission) }
    }
    
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        let closeMessageName = "newTppClose"
        let shouldClose = message.name == closeMessageName
        
        if shouldClose {
            let animated = true
            navigationController?.popViewController(animated: animated)
        }
    }
}

class KoWebConfiguration {
    /// 创建WebView配置
    static func ko_config() -> WKWebViewConfiguration {
        let config = WKWebViewConfiguration()
        ko_applyBasicConfiguration(config)
        ko_applyJavaScriptConfiguration(config)
        ko_applyMediaConfiguration(config)
        return config
    }
    
    /// 应用基础配置
    private static func ko_applyBasicConfiguration(_ config: WKWebViewConfiguration) {
        let pool = WKProcessPool()
        let dataStore = WKWebsiteDataStore.default()
        config.processPool = pool
        config.websiteDataStore = dataStore
    }
    
    /// 应用JavaScript配置
    private static func ko_applyJavaScriptConfiguration(_ config: WKWebViewConfiguration) {
        if #available(iOS 14.0, *) {
            ko_configureModernJavaScript(config)
        } else {
            ko_configureLegacyJavaScript(config)
        }
        
        let canOpenWindows = true
        config.preferences.javaScriptCanOpenWindowsAutomatically = canOpenWindows
    }
    
    /// 配置现代JavaScript
    @available(iOS 14.0, *) private static func ko_configureModernJavaScript(_ config: WKWebViewConfiguration) {
        let preferences = WKWebpagePreferences()
        let jsEnabled = true
        preferences.allowsContentJavaScript = jsEnabled
        config.defaultWebpagePreferences = preferences
    }
    
    /// 配置传统JavaScript
    private static func ko_configureLegacyJavaScript(_ config: WKWebViewConfiguration) {
        let preferences = WKPreferences()
        let jsEnabled = true
        preferences.javaScriptEnabled = jsEnabled
        config.preferences = preferences
    }
    
    /// 应用媒体配置
    private static func ko_applyMediaConfiguration(_ config: WKWebViewConfiguration) {
        let allowsInline = true
        let suppressRendering = false
        
        config.allowsInlineMediaPlayback = allowsInline
        config.mediaTypesRequiringUserActionForPlayback = []
        config.suppressesIncrementalRendering = suppressRendering
    }
}
