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

// MARK: - 视图构建阶段

private extension KoSimpleWebViewController {

    /// 视图构建入口，通过阶段管道依次执行各构建步骤
    func ko_setupViews() {
        let steps: [(KoSimpleWebViewController) -> Void] = [
            { $0.navigationController?.setNavigationBarHidden(true, animated: false) },
            { vc in
                let config = vc.ko_webViewConfigurationWithScriptBridge()
                vc.ko_webView = vc.ko_makeWebView(configuration: config)
                vc.view.addSubview(vc.ko_webView)
            },
            { $0.ko_applyLayoutPolicy() },
            { $0.ko_requirePopGestureToFailWebPan() },
            { $0.ko_setupProgressView() },
        ]
        steps.forEach { $0(self) }
    }

    /// 根据导航栏偏好分派布局策略
    func ko_applyLayoutPolicy() {
        let layoutActions: [Bool: (KoSimpleWebViewController) -> Void] = [
            true: { $0.ko_layoutWebViewFullBleedBelowTopMargin() },
            false: { $0.ko_layoutWebViewBelowBackButton() },
        ]
        layoutActions[ko_prefersNavigationBarHidden]?(self)
    }

    /// 构建注入了 JS Bridge 的 WebView 配置
    func ko_webViewConfigurationWithScriptBridge() -> WKWebViewConfiguration {
        let config = KoWebConfiguration.ko_config()
        let userContentController = WKUserContentController()
        userContentController.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
        config.userContentController = userContentController
        return config
    }

    /// 使用配置对象构造并激活 WebView
    func ko_makeWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: configuration)
        let scrollSetups: [(UIScrollView) -> Void] = [
            { $0.delaysContentTouches = false },
            { $0.isScrollEnabled = true },
            { $0.keyboardDismissMode = .none },
        ]
        scrollSetups.forEach { $0(webView.scrollView) }
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = false
        if let url = ko_url { webView.load(URLRequest(url: url)) }
        return webView
    }

    /// 全屏布局：WebView 顶部对齐 safeArea
    func ko_layoutWebViewFullBleedBelowTopMargin() {
        view.backgroundColor = .black
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(view.snp_topMargin)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }

    /// 带返回按钮布局：创建返回按钮并将 WebView 置于其下方
    func ko_layoutWebViewBelowBackButton() {
        view.backgroundColor = .white
        let backBtn = ko_buildBackButton()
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

    /// 工厂方法：构造返回按钮
    func ko_buildBackButton() -> UIButton {
        let btn = UIButton(type: .custom)
        let styleAppliers: [(UIButton) -> Void] = [
            { $0.setTitle(" ← ", for: .normal) },
            { $0.setTitleColor(.black, for: .normal) },
            { $0.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium) },
            { [self] in $0.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside) },
        ]
        styleAppliers.forEach { $0(btn) }
        return btn
    }

    /// 手势依赖：WebView 滑动手势须在系统右滑返回失败后才响应
    func ko_requirePopGestureToFailWebPan() {
        ko_webView.scrollView.panGestureRecognizer.require(toFail: navigationController!.interactivePopGestureRecognizer!)
    }

    /// 创建进度条并挂载 KVO
    func ko_setupProgressView() {
        ko_progressView = ko_buildProgressView()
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

    /// 工厂方法：构造已配置好样式的进度条
    func ko_buildProgressView() -> UIProgressView {
        let pv = UIProgressView(progressViewStyle: .bar)
        pv.progressTintColor = .systemBlue
        pv.trackTintColor = .clear
        pv.progress = 0.0
        return pv
    }
}

// MARK: - 进度控制

private extension KoSimpleWebViewController {

    /// 启动初始假进度：用带上下文闭包的 Timer 驱动阶段推进
    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0

        let startTime = Date()
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self else { timer.invalidate(); return }
            self.ko_tickInitialProgress(startTime: startTime, timer: timer)
        }
    }

    /// 单次 Tick：依据已耗时计算当前阶段目标进度并推进
    func ko_tickInitialProgress(startTime: Date, timer: Timer) {
        let elapsed = Date().timeIntervalSince(startTime)
        guard elapsed < 1.0 else {
            if ko_progressView.progress < 0.2 { ko_progressView.setProgress(0.2, animated: true) }
            ko_hasPassedInitialPhase = true
            timer.invalidate()
            ko_progressTimer = nil
            return
        }
        let target = Float(elapsed / 1.0) * 0.2
        if ko_progressView.progress < target {
            ko_progressView.setProgress(target, animated: false)
        }
    }

    /// 进度单调递增更新
    func ko_updateProgressIfNeeded(_ newProgress: Float) {
        if ko_progressView.progress < newProgress {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }

    /// 进度路由：依据加载阶段和完成状态分发处理
    func ko_handleEstimatedProgress(_ progress: Float) {
        guard progress < 1.0 else {
            ko_finishProgressAndHideBarSoon()
            return
        }
        let capped = ko_hasPassedInitialPhase ? progress : min(progress, 0.3)
        ko_updateProgressIfNeeded(capped)
    }

    /// 完成加载：满进度后延迟 0.3s 隐藏进度条
    func ko_finishProgressAndHideBarSoon() {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_progressView.setProgress(1.0, animated: false)
        ko_scheduleProgressHide(after: 0.3)
    }

    /// 调度进度条隐藏工作项
    func ko_scheduleProgressHide(after delay: Double) {
        let workItem = DispatchWorkItem { [weak self] in
            self?.ko_progressView.isHidden = true
        }
        ko_hideProgressWorkItem = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: workItem)
    }

    /// 新导航开始时重置进度条状态
    func ko_resetProgressForNewNavigation() {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_progressView.isHidden = false
        ko_progressView.progress = 0.0
        ko_startInitialProgress()
    }

    /// 销毁所有进度相关观察者和定时器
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
