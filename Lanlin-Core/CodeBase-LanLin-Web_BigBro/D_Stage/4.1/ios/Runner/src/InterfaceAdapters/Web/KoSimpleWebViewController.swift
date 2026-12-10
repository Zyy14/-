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
        /* 原实现保留：
        navigationController?.setNavigationBarHidden(true, animated: false)
        let config = ko_webViewConfigurationWithScriptBridge()
        ko_webView = ko_makeWebView(configuration: config)
        view.addSubview(ko_webView)
        if ko_prefersNavigationBarHidden {
            ko_layoutWebViewFullBleedBelowTopMargin()
        } else {
            ko_layoutWebViewBelowBackButton()
        }
        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
        */
        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_webView = ko_makeWebView(configuration: ko_webViewConfigurationWithScriptBridge())
        view.addSubview(ko_webView)
        let layoutActions: [Bool: () -> Void] = [
            true: { [weak self] in self?.ko_layoutWebViewFullBleedBelowTopMargin() },
            false: { [weak self] in self?.ko_layoutWebViewBelowBackButton() }
        ]
        layoutActions[ko_prefersNavigationBarHidden]?()
        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
    }

    func ko_webViewConfigurationWithScriptBridge() -> WKWebViewConfiguration {
        /* 原实现保留：
        let config = KoWebConfiguration.ko_config()
        let userContentController = WKUserContentController()
        userContentController.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
        config.userContentController = userContentController
        return config
        */
        let config = KoWebConfiguration.ko_config()
        [("newTppClose", KoWeakScriptMessageHandler(delegate: self))].forEach { name, handler in
            let controller = WKUserContentController()
            controller.add(handler, name: name)
            config.userContentController = controller
        }
        return config
    }

    func ko_makeWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        /* 原实现保留：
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
        */
        let webView = WKWebView(frame: .zero, configuration: configuration)
        ko_applyWebViewSettings(webView)
        ko_url.map { webView.load(URLRequest(url: $0)) }
        return webView
    }

    /// 集中配置 WebView 各项属性
    func ko_applyWebViewSettings(_ webView: WKWebView) {
        webView.layer.shouldRasterize = false
        webView.allowsBackForwardNavigationGestures = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        let scroll = webView.scrollView
        scroll.delaysContentTouches = false
        scroll.isScrollEnabled = true
        scroll.keyboardDismissMode = .none
    }

    func ko_layoutWebViewFullBleedBelowTopMargin() {
        view.backgroundColor = .black
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(view.snp_topMargin)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }

    func ko_layoutWebViewBelowBackButton() {
        /* 原实现保留：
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
        */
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

    /// 构造带返回箭头的自定义按钮
    func ko_makeBackButton() -> UIButton {
        let btn = UIButton(type: .custom)
        btn.setTitle(" ← ", for: .normal)
        btn.setTitleColor(.black, for: .normal)
        btn.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
        btn.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
        return btn
    }

    func ko_requirePopGestureToFailWebPan() {
        ko_webView.scrollView.panGestureRecognizer.require(toFail: navigationController!.interactivePopGestureRecognizer!)
    }

    func ko_setupProgressView() {
        /* 原实现保留：
        ko_progressView = UIProgressView(progressViewStyle: .bar)
        ko_progressView.progressTintColor = .systemBlue
        ko_progressView.trackTintColor = .clear
        ko_progressView.progress = 0.0
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        ko_progressView.snp.makeConstraints { ... }
        ko_startInitialProgress()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
        */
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
        /* 原实现保留：
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self else { timer.invalidate(); return }
            guard let startTime = self.ko_initialProgressStartTime else { timer.invalidate(); return }
            let elapsed = Date().timeIntervalSince(startTime)
            if elapsed >= 1.0 {
                if self.ko_progressView.progress < 0.2 { self.ko_progressView.setProgress(0.2, animated: true) }
                self.ko_hasPassedInitialPhase = true
                timer.invalidate()
                self.ko_progressTimer = nil
            } else {
                let progress = Float(elapsed / 1.0) * 0.2
                if self.ko_progressView.progress < progress { self.ko_progressView.setProgress(progress, animated: false) }
            }
        }
        */
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
        let startTime = Date()
        ko_initialProgressStartTime = startTime
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self else { timer.invalidate(); return }
            let elapsed = Date().timeIntervalSince(startTime)
            let phaseComplete = elapsed >= 1.0
            if phaseComplete {
                if self.ko_progressView.progress < 0.2 {
                    self.ko_progressView.setProgress(0.2, animated: true)
                }
                self.ko_hasPassedInitialPhase = true
                timer.invalidate()
                self.ko_progressTimer = nil
            } else {
                let target = Float(elapsed) * 0.2
                guard self.ko_progressView.progress < target else { return }
                self.ko_progressView.setProgress(target, animated: false)
            }
        }
    }

    func ko_updateProgressIfNeeded(_ newProgress: Float) {
        if ko_progressView.progress < newProgress {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }

    func ko_handleEstimatedProgress(_ progress: Float) {
        /* 原实现保留：
        if progress >= 1.0 {
            ko_finishProgressAndHideBarSoon()
        } else if ko_hasPassedInitialPhase {
            ko_updateProgressIfNeeded(progress)
        } else {
            ko_updateProgressIfNeeded(min(progress, 0.3))
        }
        */
        let strategies: [(condition: Bool, action: () -> Void)] = [
            (progress >= 1.0, { [weak self] in self?.ko_finishProgressAndHideBarSoon() }),
            (ko_hasPassedInitialPhase, { [weak self] in self?.ko_updateProgressIfNeeded(progress) }),
            (true, { [weak self] in self?.ko_updateProgressIfNeeded(min(progress, 0.3)) })
        ]
        strategies.first(where: { $0.condition })?.action()
    }

    func ko_finishProgressAndHideBarSoon() {
        /* 原实现保留：
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_progressView.setProgress(1.0, animated: false)
        let workItem = DispatchWorkItem { [weak self] in self?.ko_progressView.isHidden = true }
        ko_hideProgressWorkItem = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: workItem)
        */
        [ko_hideProgressWorkItem].compactMap { $0 }.forEach { $0.cancel() }
        ko_hideProgressWorkItem = nil
        ko_progressView.setProgress(1.0, animated: false)
        ko_scheduleProgressHide()
    }

    /// 调度延迟隐藏进度条任务
    func ko_scheduleProgressHide() {
        let task = DispatchWorkItem { [weak self] in
            self?.ko_progressView.isHidden = true
        }
        ko_hideProgressWorkItem = task
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: task)
    }

    func ko_resetProgressForNewNavigation() {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_progressView.isHidden = false
        ko_progressView.progress = 0.0
        ko_startInitialProgress()
    }

    func ko_teardownProgressObserversAndTimers() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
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
