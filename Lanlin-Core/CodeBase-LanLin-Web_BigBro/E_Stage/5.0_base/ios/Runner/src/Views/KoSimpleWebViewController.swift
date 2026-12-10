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

        if ko_prefersNavigationBarHidden {
            ko_layoutWebViewFullBleedBelowTopMargin()
        } else {
            ko_layoutWebViewBelowBackButton()
        }

        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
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
        constrain(backBtn, view) { btn, parent in
            btn.left == parent.left + 8
            btn.top == parent.safeAreaLayoutGuide.top
            btn.height == 44
        }
        constrain(ko_webView, backBtn, view) { web, btn, parent in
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
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        constrain(ko_progressView, ko_webView) { progress, web in
            progress.top == web.top
            progress.leading == progress.superview!.leading
            progress.trailing == progress.superview!.trailing
            progress.height == 2
        }

        ko_startInitialProgress()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
    }

    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil

        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0

        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self = self else {
                timer.invalidate()
                return
            }

            guard let startTime = self.ko_initialProgressStartTime else {
                timer.invalidate()
                return
            }

            let elapsed = Date().timeIntervalSince(startTime)

            if elapsed >= 1.0 {
                if self.ko_progressView.progress < 0.2 {
                    self.ko_progressView.setProgress(0.2, animated: true)
                }
                self.ko_hasPassedInitialPhase = true
                timer.invalidate()
                self.ko_progressTimer = nil
            } else {
                let progress = Float(elapsed / 1.0) * 0.2
                if self.ko_progressView.progress < progress {
                    self.ko_progressView.setProgress(progress, animated: false)
                }
            }
        }
    }

    func ko_updateProgressIfNeeded(_ newProgress: Float) {
        if ko_progressView.progress < newProgress {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }

    func ko_handleEstimatedProgress(_ progress: Float) {
        if progress >= 1.0 {
            ko_finishProgressAndHideBarSoon()
        } else if ko_hasPassedInitialPhase {
            ko_updateProgressIfNeeded(progress)
        } else {
            ko_updateProgressIfNeeded(min(progress, 0.3))
        }
    }

    func ko_finishProgressAndHideBarSoon() {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil

        ko_progressView.setProgress(1.0, animated: false)

        let workItem = DispatchWorkItem { [weak self] in
            self?.ko_progressView.isHidden = true
        }
        ko_hideProgressWorkItem = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: workItem)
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
