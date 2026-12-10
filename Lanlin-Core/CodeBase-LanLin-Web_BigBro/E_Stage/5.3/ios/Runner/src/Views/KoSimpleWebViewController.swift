import UIKit
@preconcurrency import WebKit
import Cartography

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
        ko_webView.configuration.userContentController.removeAllUserScripts()
        ko_webView.configuration.userContentController.removeScriptMessageHandler(forName: "newTppClose")
        KoApp.default.ko_onSimpleWebShow?(false)
    }
}

private extension KoSimpleWebViewController {

    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)

        let config = ko_webViewConfigurationWithScriptBridge()
        ko_webView = ko_makeWebView(configuration: config)
        view.addSubview(ko_webView)

        let applyLayout = ko_prefersNavigationBarHidden
            ? ko_layoutWebViewFullBleedBelowTopMargin
            : ko_layoutWebViewBelowBackButton
        applyLayout()

        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
    }

    func ko_webViewConfigurationWithScriptBridge() -> WKWebViewConfiguration {
        let bridge = KoWeakScriptMessageHandler(delegate: self)
        let contentCtrl = WKUserContentController()
        contentCtrl.add(bridge, name: "newTppClose")
        let config = KoWebConfiguration.ko_config()
        config.userContentController = contentCtrl
        return config
    }

    func ko_makeWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = self
        webView.uiDelegate = self

        let sv = webView.scrollView
        sv.delaysContentTouches = false
        sv.isScrollEnabled = true
        sv.keyboardDismissMode = .none

        webView.layer.shouldRasterize = false
        webView.allowsBackForwardNavigationGestures = false

        guard let targetURL = ko_url else { return webView }
        webView.load(URLRequest(url: targetURL))
        return webView
    }

    func ko_layoutWebViewFullBleedBelowTopMargin() {
        view.backgroundColor = .black
        ko_webView.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            ko_webView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            ko_webView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            ko_webView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            ko_webView.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
    }

    func ko_layoutWebViewBelowBackButton() {
        view.backgroundColor = .white
        let backBtn = ko_makeBackButton()
        view.addSubview(backBtn)
        constrain(backBtn, ko_webView, view) { btn, web, parent in
            btn.left == parent.left + 8
            btn.top == parent.safeAreaLayoutGuide.top
            btn.height == 44
            web.top == btn.bottom
            web.leading == parent.leading
            web.trailing == parent.trailing
            web.bottom == parent.bottom
        }
    }

    /// 返回按钮工厂
    func ko_makeBackButton() -> UIButton {
        let btn = UIButton(type: .custom)
        btn.setTitle(" \u{2190} ", for: .normal)
        btn.setTitleColor(.black, for: .normal)
        btn.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
        btn.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
        return btn
    }

    func ko_requirePopGestureToFailWebPan() {
        if let popGesture = navigationController?.interactivePopGestureRecognizer {
            ko_webView.scrollView.panGestureRecognizer.require(toFail: popGesture)
        }
    }

    func ko_setupProgressView() {
        let bar = UIProgressView(progressViewStyle: .bar)
        bar.progressTintColor = .systemBlue
        bar.trackTintColor = .clear
        bar.progress = 0.0
        ko_progressView = bar

        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        constrain(ko_progressView, ko_webView) { progress, web in
            progress.top == web.top
            progress.leading == progress.superview!.leading
            progress.trailing == progress.superview!.trailing
            progress.height == 2
        }

        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
        ko_startInitialProgress()
    }

    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0

        let origin = Date()
        ko_initialProgressStartTime = origin

        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self = self, let startTime = self.ko_initialProgressStartTime else {
                timer.invalidate()
                return
            }
            let elapsed = Date().timeIntervalSince(startTime)
            let finished = elapsed >= 1.0
            let target = finished ? Float(0.2) : Float(elapsed / 1.0) * 0.2

            if self.ko_progressView.progress < target {
                self.ko_progressView.setProgress(target, animated: finished)
            }

            if finished {
                self.ko_hasPassedInitialPhase = true
                timer.invalidate()
                self.ko_progressTimer = nil
            }
        }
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
        let clamped = ko_hasPassedInitialPhase ? progress : min(progress, 0.3)
        ko_updateProgressIfNeeded(clamped)
    }

    func ko_finishProgressAndHideBarSoon() {
        ko_cancelPendingHide()
        ko_progressView.setProgress(1.0, animated: false)

        weak var ref = self
        let hideTask = DispatchWorkItem {
            ref?.ko_progressView.isHidden = true
        }
        ko_hideProgressWorkItem = hideTask
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: hideTask)
    }

    /// 取消待执行的进度条隐藏任务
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
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_cancelPendingHide()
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
