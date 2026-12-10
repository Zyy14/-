import UIKit
@preconcurrency import WebKit
import Cartography

class KoSimpleWebViewController: KoBaseViewController {

    var ko_prefersNavigationBarHidden = false
    var ko_webView: WKWebView!
    var ko_url: URL?
    var ko_progressView: UIProgressView!
    private var ko_progressTimer: Timer?
    private var ko_progressDeadline: Date?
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
        ko_webView.configuration.userContentController.removeAllUserScripts()
        ko_webView.configuration.userContentController.removeScriptMessageHandler(forName: "newTppClose")
        KoApp.default.ko_onSimpleWebShow?(false)
    }
}

private extension KoSimpleWebViewController {

    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_webView = ko_makeWebView(configuration: ko_webViewConfigurationWithScriptBridge())
        view.addSubview(ko_webView)
        let applyLayout = ko_prefersNavigationBarHidden
            ? ko_layoutWebViewFullBleedBelowTopMargin
            : ko_layoutWebViewBelowBackButton
        applyLayout()
        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
    }

    func ko_webViewConfigurationWithScriptBridge() -> WKWebViewConfiguration {
        let controller = WKUserContentController()
        let handler = KoWeakScriptMessageHandler(delegate: self)
        controller.add(handler, name: "newTppClose")
        let config = KoWebConfiguration.ko_config()
        config.userContentController = controller
        return config
    }

    func ko_makeWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.layer.shouldRasterize = false
        webView.allowsBackForwardNavigationGestures = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        do {
            let sv = webView.scrollView
            sv.delaysContentTouches = false
            sv.isScrollEnabled = true
            sv.keyboardDismissMode = .none
        }
        if let targetURL = ko_url {
            webView.load(URLRequest(url: targetURL))
        }
        return webView
    }

    func ko_layoutWebViewFullBleedBelowTopMargin() {
        view.backgroundColor = .black
        constrain(ko_webView, view) { web, parent in
            web.top == parent.safeAreaLayoutGuide.top
            web.leading == parent.leading
            web.trailing == parent.trailing
            web.bottom == parent.bottom
        }
    }

    func ko_layoutWebViewBelowBackButton() {
        view.backgroundColor = .white
        let backBtn = UIButton(type: .custom)
        backBtn.setTitle(" \u{2190} ", for: .normal)
        backBtn.setTitleColor(.black, for: .normal)
        backBtn.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
        backBtn.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
        view.addSubview(backBtn)
        constrain(ko_webView, backBtn, view) { web, btn, parent in
            btn.left == parent.left + 8
            btn.top == parent.safeAreaLayoutGuide.top
            btn.height == 44
            web.top == btn.bottom
            web.leading == parent.leading
            web.trailing == parent.trailing
            web.bottom == parent.bottom
        }
    }

    func ko_requirePopGestureToFailWebPan() {
        if let popGesture = navigationController?.interactivePopGestureRecognizer {
            ko_webView.scrollView.panGestureRecognizer.require(toFail: popGesture)
        }
    }

    func ko_setupProgressView() {
        ko_progressView = UIProgressView(progressViewStyle: .bar)
        ko_progressView.progressTintColor = .systemBlue
        ko_progressView.trackTintColor = .clear
        ko_progressView.progress = 0.0
        ko_installProgressViewInHierarchy()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
        ko_startInitialProgress()
    }

    // 将进度条嵌入视图层级并设置约束
    func ko_installProgressViewInHierarchy() {
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        constrain(ko_progressView, ko_webView) { progress, web in
            progress.top == web.top
            progress.leading == progress.superview!.leading
            progress.trailing == progress.superview!.trailing
            progress.height == 2
        }
    }

    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
        ko_progressDeadline = Date().addingTimeInterval(1.0)
        ko_scheduleNextProgressTick()
    }

    // 递归单次定时器驱动初始进度推进
    func ko_scheduleNextProgressTick() {
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: false) { [weak self] _ in
            guard let self = self, let deadline = self.ko_progressDeadline else { return }
            let remaining = deadline.timeIntervalSinceNow
            if remaining <= 0 {
                if self.ko_progressView.progress < 0.2 {
                    self.ko_progressView.setProgress(0.2, animated: true)
                }
                self.ko_hasPassedInitialPhase = true
                self.ko_progressTimer = nil
            } else {
                let fraction = Float(1.0 - remaining) * 0.2
                if self.ko_progressView.progress < fraction {
                    self.ko_progressView.setProgress(fraction, animated: false)
                }
                self.ko_scheduleNextProgressTick()
            }
        }
    }

    func ko_updateProgressIfNeeded(_ newProgress: Float) {
        if ko_progressView.progress < newProgress {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }

    func ko_handleEstimatedProgress(_ progress: Float) {
        let ceiling: Float = ko_hasPassedInitialPhase ? 1.0 : 0.3
        if progress >= 1.0 {
            ko_finishProgressAndHideBarSoon()
        } else {
            ko_updateProgressIfNeeded(min(progress, ceiling))
        }
    }

    func ko_finishProgressAndHideBarSoon() {
        ko_cancelPendingHide()
        ko_progressView.setProgress(1.0, animated: false)
        let workItem = DispatchWorkItem { [weak self] in
            self?.ko_progressView.isHidden = true
        }
        ko_hideProgressWorkItem = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: workItem)
    }

    // 取消挂起的进度条隐藏任务
    func ko_cancelPendingHide() {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
    }

    func ko_resetProgressForNewNavigation() {
        ko_cancelPendingHide()
        ko_progressView.isHidden = false
        ko_progressView.progress = 0.0
        ko_startInitialProgress()
    }

    func ko_teardownProgressObserversAndTimers() {
        ko_webView?.removeObserver(self, forKeyPath: "estimatedProgress")
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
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
