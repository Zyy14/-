//
//  KoSimpleWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/28.
//

import UIKit
@preconcurrency import WebKit

/// 进度条阶段状态上下文
struct KoProgressContext {
    var startTime: Date?
    var hasPassedInitialPhase: Bool
    var pendingHideItem: DispatchWorkItem?

    init() {
        startTime = nil
        hasPassedInitialPhase = false
        pendingHideItem = nil
    }
}

class KoSimpleWebViewController: KoBaseViewController {
    var ko_prefersNavigationBarHidden = false
    var ko_webView: WKWebView!
    var ko_url: URL?
    var ko_progressView: UIProgressView!
    private var ko_progressTimer: Timer?
    private var ko_progressCtx = KoProgressContext()

    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        KoApp.default.ko_onSimpleWebShow?(true)
    }

    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey: Any]?, context: UnsafeMutableRawPointer?) {
        if keyPath == "estimatedProgress" {
            ko_handleEstimatedProgress(Float(ko_webView.estimatedProgress))
        } else {
            super.observeValue(forKeyPath: keyPath, of: object, change: change, context: context)
        }
    }

    deinit {
        ko_teardownProgressObserversAndTimers()
        KoApp.default.ko_onSimpleWebShow?(false)
    }
}

private extension KoSimpleWebViewController {
    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)
        let builder = KoWebViewBuilder(owner: self)
        ko_webView = builder.ko_buildWithURL(ko_url)
        view.addSubview(ko_webView)
        ko_applyLayoutMode()
        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
    }

    /// 根据模式分派布局策略
    func ko_applyLayoutMode() {
        let layouts: [Bool: () -> Void] = [
            true: { [weak self] in self?.ko_layoutWebViewFullBleedBelowTopMargin() },
            false: { [weak self] in self?.ko_layoutWebViewBelowBackButton() }
        ]
        layouts[ko_prefersNavigationBarHidden]?()
    }

    func ko_webViewConfigurationWithScriptBridge() -> WKWebViewConfiguration {
        let config = KoWebConfiguration.ko_config()
        let userContentController = WKUserContentController()
        userContentController.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
        config.userContentController = userContentController
        return config
    }

    func ko_makeWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.scrollView.delaysContentTouches = false
        webView.scrollView.isScrollEnabled = true
        webView.scrollView.keyboardDismissMode = .none
        webView.allowsBackForwardNavigationGestures = false
        if let url = ko_url {
            webView.load(URLRequest(url: url))
        }
        return webView
    }

    func ko_layoutWebViewFullBleedBelowTopMargin() {
        view.backgroundColor = .black
        let topAnchor = view.snp_topMargin
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(topAnchor)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }

    func ko_layoutWebViewBelowBackButton() {
        view.backgroundColor = .white
        let backBtn = ko_makeBackButton()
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

    /// 构造并配置返回按钮
    func ko_makeBackButton() -> UIButton {
        let backBtn = UIButton(type: .custom)
        backBtn.setTitle(" ← ", for: .normal)
        backBtn.setTitleColor(.black, for: .normal)
        backBtn.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
        backBtn.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
        return backBtn
    }

    func ko_requirePopGestureToFailWebPan() {
        ko_webView.scrollView.panGestureRecognizer.require(toFail: navigationController!.interactivePopGestureRecognizer!)
    }

    func ko_setupProgressView() {
        let pv = UIProgressView(progressViewStyle: .bar)
        pv.progressTintColor = .systemBlue
        pv.trackTintColor = .clear
        pv.progress = 0.0
        ko_progressView = pv
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        ko_progressView.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
        ko_startInitialProgress()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
    }

    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_progressCtx.startTime = Date()
        ko_progressCtx.hasPassedInitialPhase = false
        ko_progressView.progress = 0.0

        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self else { timer.invalidate(); return }
            guard let startTime = self.ko_progressCtx.startTime else { timer.invalidate(); return }

            let elapsed = Date().timeIntervalSince(startTime)
            self.ko_tickInitialProgressTimer(elapsed: elapsed, timer: timer)
        }
    }

    /// 处理初始阶段定时器每次触发
    func ko_tickInitialProgressTimer(elapsed: TimeInterval, timer: Timer) {
        if elapsed >= 1.0 {
            if ko_progressView.progress < 0.2 {
                ko_progressView.setProgress(0.2, animated: true)
            }
            ko_progressCtx.hasPassedInitialPhase = true
            timer.invalidate()
            ko_progressTimer = nil
        } else {
            let progress = Float(elapsed / 1.0) * 0.2
            if ko_progressView.progress < progress {
                ko_progressView.setProgress(progress, animated: false)
            }
        }
    }

    func ko_updateProgressIfNeeded(_ newProgress: Float) {
        if ko_progressView.progress < newProgress {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }

    func ko_handleEstimatedProgress(_ progress: Float) {
        let hasPassedInitial = ko_progressCtx.hasPassedInitialPhase
        let stages: [(condition: () -> Bool, action: () -> Void)] = [
            ({ progress >= 1.0 }, { [weak self] in self?.ko_finishProgressAndHideBarSoon() }),
            ({ hasPassedInitial }, { [weak self] in self?.ko_updateProgressIfNeeded(progress) }),
            ({ true }, { [weak self] in self?.ko_updateProgressIfNeeded(min(progress, 0.3)) })
        ]
        stages.first(where: { $0.condition() })?.action()
    }

    func ko_finishProgressAndHideBarSoon() {
        ko_progressCtx.pendingHideItem?.cancel()
        ko_progressCtx.pendingHideItem = nil
        ko_progressView.setProgress(1.0, animated: false)
        let workItem = DispatchWorkItem { [weak self] in
            self?.ko_progressView.isHidden = true
        }
        ko_progressCtx.pendingHideItem = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: workItem)
    }

    func ko_resetProgressForNewNavigation() {
        ko_progressCtx.pendingHideItem?.cancel()
        ko_progressCtx.pendingHideItem = nil
        ko_progressView.isHidden = false
        ko_progressView.progress = 0.0
        ko_startInitialProgress()
    }

    func ko_teardownProgressObserversAndTimers() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_progressCtx.pendingHideItem?.cancel()
        ko_progressCtx.pendingHideItem = nil
        ko_webView?.removeObserver(self, forKeyPath: "estimatedProgress")
    }

    @objc func ko_onBack() {
        navigationController?.popViewController(animated: true)
    }
}

extension KoSimpleWebViewController: WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }

    public func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        ko_resetProgressForNewNavigation()
    }

    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }

    @available(iOS 15.0, *)
    public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "newTppClose" {
            ko_onBack()
        }
    }
}

/// WebView 构建门面，封装配置与初始化流程
class KoWebViewBuilder {
    private let ko_ownerRef: KoSimpleWebViewController

    init(owner: KoSimpleWebViewController) {
        ko_ownerRef = owner
    }

    /// 构建并返回配置好的 WKWebView
    func ko_buildWithURL(_ url: URL?) -> WKWebView {
        let config = ko_buildConfiguration()
        let webView = ko_assembleWebView(config: config, url: url)
        return webView
    }

    private func ko_buildConfiguration() -> WKWebViewConfiguration {
        let config = KoWebConfiguration.ko_config()
        let ucc = WKUserContentController()
        ucc.add(KoWeakScriptMessageHandler(delegate: ko_ownerRef), name: "newTppClose")
        config.userContentController = ucc
        return config
    }

    private func ko_assembleWebView(config: WKWebViewConfiguration, url: URL?) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: config)
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = ko_ownerRef
        webView.uiDelegate = ko_ownerRef
        webView.scrollView.delaysContentTouches = false
        webView.scrollView.isScrollEnabled = true
        webView.scrollView.keyboardDismissMode = .none
        webView.allowsBackForwardNavigationGestures = false
        if let url { webView.load(URLRequest(url: url)) }
        return webView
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
