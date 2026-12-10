//
//  KoSimpleWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/28.
//

import UIKit
@preconcurrency import WebKit

// MARK: - 进度阶段状态机

/// 进度条阶段状态
private struct KoProgressPhase {
    static let warming = "warming"
    static let tracking = "tracking"
    static let finished = "finished"
}

/// 进度处理器节点：链式责任传递
private struct KoProgressHandlerNode {
    let phase: String
    let threshold: Float
    let handler: (Float) -> Float
}

class KoSimpleWebViewController: KoBaseViewController {
    var ko_prefersNavigationBarHidden = false
    var ko_webView: WKWebView!
    var ko_url: URL?
    var ko_progressView: UIProgressView!
    private var ko_progressTimer: Timer?
    private var ko_initialProgressStartTime: Date?
    private var ko_hasPassedInitialPhase = false
    private var ko_hideProgressWorkItem: DispatchWorkItem?
    /// 当前进度阶段状态
    private var ko_currentPhase = KoProgressPhase.warming
    /// 责任链节点列表
    private var ko_progressHandlerChain: [KoProgressHandlerNode] = []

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

// MARK: - WebView 配置描述驱动构建

/// WebView 行为描述，驱动创建过程（C2-配置描述对象）
private struct KoWebViewBehavior {
    var shouldRasterize: Bool
    var delaysContentTouches: Bool
    var scrollEnabled: Bool
    var keyboardDismissMode: UIScrollView.KeyboardDismissMode
    var allowsBackForwardGestures: Bool

    static func ko_standard() -> KoWebViewBehavior {
        return KoWebViewBehavior(
            shouldRasterize: false,
            delaysContentTouches: false,
            scrollEnabled: true,
            keyboardDismissMode: .none,
            allowsBackForwardGestures: false
        )
    }
}

private extension KoSimpleWebViewController {
    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)
        let config = ko_webViewConfigurationWithScriptBridge()
        ko_webView = ko_makeWebView(configuration: config)
        view.addSubview(ko_webView)
        ko_applyLayout(fullBleed: ko_prefersNavigationBarHidden)
        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
    }

    func ko_webViewConfigurationWithScriptBridge() -> WKWebViewConfiguration {
        let config = KoWebConfiguration.ko_config()
        let messageHandler = KoWeakScriptMessageHandler(delegate: self)
        let controller = ko_makeUserContentController(attaching: messageHandler)
        config.userContentController = controller
        return config
    }

    /// 构建注入了消息处理器的 WKUserContentController
    func ko_makeUserContentController(attaching handler: WKScriptMessageHandler) -> WKUserContentController {
        let controller = WKUserContentController()
        controller.add(handler, name: "newTppClose")
        return controller
    }

    func ko_makeWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        let behavior = KoWebViewBehavior.ko_standard()
        let webView = WKWebView(frame: .zero, configuration: configuration)
        ko_applyBehavior(behavior, to: webView)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        ko_url.map { webView.load(URLRequest(url: $0)) }
        return webView
    }

    /// 将行为描述批量应用到 webView（备忘录快照驱动）
    func ko_applyBehavior(_ behavior: KoWebViewBehavior, to webView: WKWebView) {
        webView.layer.shouldRasterize = behavior.shouldRasterize
        webView.scrollView.delaysContentTouches = behavior.delaysContentTouches
        webView.scrollView.isScrollEnabled = behavior.scrollEnabled
        webView.scrollView.keyboardDismissMode = behavior.keyboardDismissMode
        webView.allowsBackForwardNavigationGestures = behavior.allowsBackForwardGestures
    }

    /// 根据模式分派布局
    func ko_applyLayout(fullBleed: Bool) {
        if fullBleed {
            ko_layoutWebViewFullBleedBelowTopMargin()
        } else {
            ko_layoutWebViewBelowBackButton()
        }
    }

    func ko_layoutWebViewFullBleedBelowTopMargin() {
        view.backgroundColor = .black
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(view.snp_topMargin)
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

    /// 构建并配置返回按钮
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

    // MARK: - 进度条：状态机 + 责任链（E2 + A2）

    func ko_setupProgressView() {
        ko_progressView = ko_buildProgressBar()
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        ko_progressView.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
        ko_buildProgressHandlerChain()
        ko_startInitialProgress()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
    }

    /// 构建进度条视图
    func ko_buildProgressBar() -> UIProgressView {
        let bar = UIProgressView(progressViewStyle: .bar)
        bar.progressTintColor = .systemBlue
        bar.trackTintColor = .clear
        bar.progress = 0.0
        return bar
    }

    /// 构建责任链：warming → tracking → finished，每个节点负责对应阶段的进度映射
    func ko_buildProgressHandlerChain() {
        ko_progressHandlerChain = [
            KoProgressHandlerNode(phase: KoProgressPhase.warming, threshold: 1.0, handler: { p in
                min(p, 0.3)
            }),
            KoProgressHandlerNode(phase: KoProgressPhase.tracking, threshold: Float.greatestFiniteMagnitude, handler: { p in
                p
            })
        ]
    }

    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil

        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_currentPhase = KoProgressPhase.warming
        ko_progressView.progress = 0.0

        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self else {
                timer.invalidate()
                return
            }
            self.ko_tickWarmingPhase(timer: timer)
        }
    }

    /// 定时器 tick：暖身阶段状态机驱动
    func ko_tickWarmingPhase(timer: Timer) {
        guard let startTime = ko_initialProgressStartTime else {
            timer.invalidate()
            return
        }
        let elapsed = Date().timeIntervalSince(startTime)
        let didComplete = ko_advanceWarmingState(elapsed: elapsed, timer: timer)
        if !didComplete {
            let candidate = Float(elapsed / 1.0) * 0.2
            if ko_progressView.progress < candidate {
                ko_progressView.setProgress(candidate, animated: false)
            }
        }
    }

    /// 推进暖身状态机，返回是否已完成
    func ko_advanceWarmingState(elapsed: TimeInterval, timer: Timer) -> Bool {
        guard elapsed >= 1.0 else { return false }
        if ko_progressView.progress < 0.2 {
            ko_progressView.setProgress(0.2, animated: true)
        }
        ko_hasPassedInitialPhase = true
        ko_currentPhase = KoProgressPhase.tracking
        timer.invalidate()
        ko_progressTimer = nil
        return true
    }

    func ko_updateProgressIfNeeded(_ newProgress: Float) {
        if ko_progressView.progress < newProgress {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }

    func ko_handleEstimatedProgress(_ progress: Float) {
        guard progress < 1.0 else {
            ko_finishProgressAndHideBarSoon()
            return
        }
        let mapped = ko_progressHandlerChain
            .first { $0.phase == ko_currentPhase }
            .map { $0.handler(progress) } ?? min(progress, 0.3)
        ko_updateProgressIfNeeded(mapped)
    }

    func ko_finishProgressAndHideBarSoon() {
        ko_cancelPendingHideWork()
        ko_progressView.setProgress(1.0, animated: false)
        ko_scheduleProgressBarHide(after: 0.3)
    }

    /// 取消待执行的隐藏任务
    func ko_cancelPendingHideWork() {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
    }

    /// 调度进度条隐藏
    func ko_scheduleProgressBarHide(after delay: Double) {
        let workItem = DispatchWorkItem { [weak self] in
            self?.ko_progressView.isHidden = true
        }
        ko_hideProgressWorkItem = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: workItem)
    }

    func ko_resetProgressForNewNavigation() {
        ko_cancelPendingHideWork()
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
