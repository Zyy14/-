//
//  KoSimpleWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/28.
//

import UIKit
@preconcurrency import WebKit

// MARK: - Progress Coordinator (D3: 层次解耦，进度状态与控制器分离)

/// 进度条协调器，负责管理加载进度的全生命周期状态
class KoProgressCoordinator {
    private weak var ko_progressView: UIProgressView?
    private var ko_timer: Timer?
    private var ko_startTime: Date?
    private var ko_pendingHide: DispatchWorkItem?
    var ko_hasPassedInitialPhase = false

    func ko_attach(_ view: UIProgressView) {
        ko_progressView = view
    }

    func ko_beginForNavigation() {
        ko_pendingHide?.cancel()
        ko_pendingHide = nil
        ko_progressView?.isHidden = false
        ko_progressView?.progress = 0.0
        ko_launchSimulatedPhase()
    }

    /// 模拟初始阶段：1 秒内线性推进到 0.2
    func ko_launchSimulatedPhase() {
        ko_timer?.invalidate()
        ko_timer = nil
        ko_hasPassedInitialPhase = false
        ko_startTime = Date()

        ko_timer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] t in
            guard let self, let start = self.ko_startTime else { t.invalidate(); return }
            let elapsed = Date().timeIntervalSince(start)
            if elapsed >= 1.0 {
                self.ko_applyProgress(max(self.ko_progressView?.progress ?? 0, 0.2), animated: true)
                self.ko_hasPassedInitialPhase = true
                t.invalidate()
                self.ko_timer = nil
            } else {
                self.ko_applyProgress(Float(elapsed / 1.0) * 0.2, animated: false)
            }
        }
    }

    func ko_receiveEstimated(_ progress: Float) {
        switch progress {
        case 1.0...:
            ko_complete()
        default:
            let capped = ko_hasPassedInitialPhase ? progress : min(progress, 0.3)
            ko_applyProgress(capped, animated: true)
        }
    }

    func ko_teardown() {
        ko_timer?.invalidate()
        ko_timer = nil
        ko_pendingHide?.cancel()
        ko_pendingHide = nil
    }

    private func ko_complete() {
        ko_pendingHide?.cancel()
        ko_progressView?.setProgress(1.0, animated: false)
        let item = DispatchWorkItem { [weak self] in self?.ko_progressView?.isHidden = true }
        ko_pendingHide = item
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: item)
    }

    private func ko_applyProgress(_ value: Float, animated: Bool) {
        guard let pv = ko_progressView, pv.progress < value else { return }
        pv.setProgress(value, animated: animated)
    }
}

// MARK: - KoSimpleWebViewController

class KoSimpleWebViewController: KoBaseViewController {
    var ko_prefersNavigationBarHidden = false
    var ko_webView: WKWebView!
    var ko_url: URL?
    var ko_progressView: UIProgressView!
    private var ko_coordinator = KoProgressCoordinator()

    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        KoApp.default.ko_onSimpleWebShow?(true)
    }

    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey: Any]?, context: UnsafeMutableRawPointer?) {
        if keyPath == "estimatedProgress" {
            ko_coordinator.ko_receiveEstimated(Float(ko_webView.estimatedProgress))
        } else {
            super.observeValue(forKeyPath: keyPath, of: object, change: change, context: context)
        }
    }

    deinit {
        ko_coordinator.ko_teardown()
        ko_webView?.removeObserver(self, forKeyPath: "estimatedProgress")
        KoApp.default.ko_onSimpleWebShow?(false)
    }
}

private extension KoSimpleWebViewController {
    
    // E3: 用层次化安装步骤抽象组装过程，按阶段提取为独立 install 方法
    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_installWebView()
        ko_installLayout()
        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
    }

    func ko_installWebView() {
        let config = ko_webViewConfigurationWithScriptBridge()
        ko_webView = ko_makeWebView(configuration: config)
        view.addSubview(ko_webView)
    }

    func ko_installLayout() {
        let layoutAction: () -> Void = ko_prefersNavigationBarHidden
            ? { [unowned self] in self.ko_layoutWebViewFullBleedBelowTopMargin() }
            : { [unowned self] in self.ko_layoutWebViewBelowBackButton() }
        layoutAction()
    }

    func ko_webViewConfigurationWithScriptBridge() -> WKWebViewConfiguration {
        let config = KoWebConfiguration.ko_config()
        let userContentController = WKUserContentController()
        userContentController.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
        config.userContentController = userContentController
        return config
    }

    
    // D3: 将 WebView 属性配置与加载触发拆分为两个层次，通过 configure + loadIfNeeded 传递
    func ko_makeWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: configuration)
        ko_configureWebViewProperties(webView)
        ko_url.map { webView.load(URLRequest(url: $0)) }
        return webView
    }

    func ko_configureWebViewProperties(_ webView: WKWebView) {
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.scrollView.delaysContentTouches = false
        webView.scrollView.isScrollEnabled = true
        webView.scrollView.keyboardDismissMode = .none
        webView.allowsBackForwardNavigationGestures = false
    }

    func ko_layoutWebViewFullBleedBelowTopMargin() {
        view.backgroundColor = .black
        ko_webView.snp.makeConstraints { make in
            make.top.equalTo(view.snp_topMargin)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }

    
    // E3+D3: 将按钮创建与布局分离为独立层，通过返回值传递锚点依赖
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

    
    // D3: 将进度视图的创建、布局、协调器挂载拆分为三个分层职责
    func ko_setupProgressView() {
        ko_progressView = ko_buildProgressView()
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        ko_progressView.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
        ko_coordinator.ko_attach(ko_progressView)
        ko_coordinator.ko_beginForNavigation()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
    }

    func ko_buildProgressView() -> UIProgressView {
        let pv = UIProgressView(progressViewStyle: .bar)
        pv.progressTintColor = .systemBlue
        pv.trackTintColor = .clear
        pv.progress = 0.0
        return pv
    }

    func ko_resetProgressForNewNavigation() {
        ko_coordinator.ko_beginForNavigation()
    }

    func ko_teardownProgressObserversAndTimers() {
        ko_coordinator.ko_teardown()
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
