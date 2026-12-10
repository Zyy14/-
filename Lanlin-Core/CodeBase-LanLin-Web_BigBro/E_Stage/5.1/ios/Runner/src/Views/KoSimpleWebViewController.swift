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

    // D1: 封装WebView安装流程为独立helper，setupViews变为高层编排
    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_installWebView()
        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
    }

    // 封装config→create→add→layout完整流程
    func ko_installWebView() {
        let config = ko_webViewConfigurationWithScriptBridge()
        ko_webView = ko_makeWebView(configuration: config)
        view.addSubview(ko_webView)
        if ko_prefersNavigationBarHidden {
            ko_layoutWebViewFullBleedBelowTopMargin()
        } else {
            ko_layoutWebViewBelowBackButton()
        }
    }

    // E1: 重组创建顺序 handler→controller→config（原为config→controller→handler）
    func ko_webViewConfigurationWithScriptBridge() -> WKWebViewConfiguration {
        let handler = KoWeakScriptMessageHandler(delegate: self)
        let controller = WKUserContentController()
        controller.add(handler, name: "newTppClose")
        let config = KoWebConfiguration.ko_config()
        config.userContentController = controller
        return config
    }

    // B2: 局部变量聚合scrollView引用，属性分组重排
    func ko_makeWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.layer.shouldRasterize = false
        webView.allowsBackForwardNavigationGestures = false
        let scroll = webView.scrollView
        scroll.delaysContentTouches = false
        scroll.isScrollEnabled = true
        scroll.keyboardDismissMode = .none
        if let target = ko_url {
            webView.load(URLRequest(url: target))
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

    // C1: 提取按钮工厂 + 合并两个constrain为单次3-view调用
    func ko_layoutWebViewBelowBackButton() {
        view.backgroundColor = .white
        let backBtn = ko_createBackButton()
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

    // 返回按钮工厂
    func ko_createBackButton() -> UIButton {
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

    // E3: 局部变量延迟赋值 + 3-view constrain替代superview!解引用
    func ko_setupProgressView() {
        let bar = UIProgressView(progressViewStyle: .bar)
        bar.trackTintColor = .clear
        bar.progressTintColor = .systemBlue
        bar.progress = 0.0
        ko_progressView = bar
        view.addSubview(bar)
        view.bringSubviewToFront(bar)
        constrain(bar, ko_webView, view) { progress, web, parent in
            progress.top == web.top
            progress.leading == parent.leading
            progress.trailing == parent.trailing
            progress.height == 2
        }
        ko_startInitialProgress()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
    }

    // A3: 定时器回调体提取为命名方法，简化闭包为单行分发
    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0

        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            self?.ko_tickInitialProgress(timer) ?? timer.invalidate()
        }
    }

    // 定时器tick处理：哨兵值驱动的阶段判定
    func ko_tickInitialProgress(_ timer: Timer) {
        var elapsed: TimeInterval = -1
        if let anchor = ko_initialProgressStartTime {
            elapsed = Date().timeIntervalSince(anchor)
        }
        if elapsed < 0 {
            timer.invalidate()
            return
        }
        if elapsed >= 1.0 {
            ko_updateProgressIfNeeded(0.2)
            ko_hasPassedInitialPhase = true
            timer.invalidate()
            ko_progressTimer = nil
        } else {
            let target = Float(elapsed) * 0.2
            if ko_progressView.progress < target {
                ko_progressView.setProgress(target, animated: false)
            }
        }
    }

    func ko_updateProgressIfNeeded(_ newProgress: Float) {
        if ko_progressView.progress < newProgress {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }

    // A2: if-else链扁平化为early return + 三元运算目标值分发
    func ko_handleEstimatedProgress(_ progress: Float) {
        if progress >= 1.0 {
            ko_finishProgressAndHideBarSoon()
            return
        }
        let target = ko_hasPassedInitialPhase ? progress : min(progress, 0.3)
        ko_updateProgressIfNeeded(target)
    }

    // D2: 通过共享cancel helper重组依赖
    func ko_finishProgressAndHideBarSoon() {
        ko_cancelPendingProgressHide()
        ko_progressView.setProgress(1.0, animated: false)
        let item = DispatchWorkItem { [weak self] in
            self?.ko_progressView.isHidden = true
        }
        ko_hideProgressWorkItem = item
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: item)
    }

    // 集中管理hideWorkItem的取消与置空
    func ko_cancelPendingProgressHide() {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
    }

    func ko_resetProgressForNewNavigation() {
        ko_cancelPendingProgressHide()
        ko_progressView.isHidden = false
        ko_progressView.progress = 0.0
        ko_startInitialProgress()
    }

    func ko_teardownProgressObserversAndTimers() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_cancelPendingProgressHide()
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
