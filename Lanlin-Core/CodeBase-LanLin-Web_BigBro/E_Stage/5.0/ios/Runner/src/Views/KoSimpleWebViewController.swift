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

    /// A1: 通过布局模式状态驱动执行路径，分离"隐藏栏"与"显示返回键"两个决策分支
    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)

        let config = ko_webViewConfigurationWithScriptBridge()
        ko_webView = ko_makeWebView(configuration: config)
        view.addSubview(ko_webView)

        let layoutActions: [Bool: () -> Void] = [
            true: { [weak self] in self?.ko_layoutWebViewFullBleedBelowTopMargin() },
            false: { [weak self] in self?.ko_layoutWebViewBelowBackButton() }
        ]
        layoutActions[ko_prefersNavigationBarHidden]?()

        ko_requirePopGestureToFailWebPan()
        ko_setupProgressView()
    }

    /// E1: 声明式构建 userContentController，将注册步骤和配置赋值解耦
    func ko_webViewConfigurationWithScriptBridge() -> WKWebViewConfiguration {
        let config = KoWebConfiguration.ko_config()
        let controller = WKUserContentController()
        [("newTppClose", KoWeakScriptMessageHandler(delegate: self))].forEach {
            controller.add($0.1, name: $0.0)
        }
        config.userContentController = controller
        return config
    }

    /// B3: 分步骤建造者式配置：先构造实例，再配置 scrollView 属性，最后加载资源
    func ko_makeWebView(configuration: WKWebViewConfiguration) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = false
        ko_configureScrollView(webView.scrollView)
        ko_url.map { webView.load(URLRequest(url: $0)) }
        return webView
    }

    /// 配置 WebView scrollView 属性
    func ko_configureScrollView(_ scrollView: UIScrollView) {
        scrollView.delaysContentTouches = false
        scrollView.isScrollEnabled = true
        scrollView.keyboardDismissMode = .none
    }

    /// D1: 背景色设置与约束调用分离，通过独立步骤屏蔽布局细节
    func ko_layoutWebViewFullBleedBelowTopMargin() {
        ko_applyFullBleedBackground()
        constrain(ko_webView, view) { web, parent in
            web.top == parent.safeAreaLayoutGuide.top
            web.leading == parent.leading
            web.trailing == parent.trailing
            web.bottom == parent.bottom
        }
    }

    /// 设置全屏模式背景色
    func ko_applyFullBleedBackground() {
        view.backgroundColor = .black
    }

    /// A3: 拆分为"构造返回按钮"和"布局两者位置关系"两个独立阶段
    func ko_layoutWebViewBelowBackButton() {
        view.backgroundColor = .white
        let backBtn = ko_buildBackButton()
        view.addSubview(backBtn)
        ko_applyBackButtonAndWebViewConstraints(backBtn)
    }

    /// 构造返回按钮
    func ko_buildBackButton() -> UIButton {
        let btn = UIButton(type: .custom)
        btn.setTitle(" \u{2190} ", for: .normal)
        btn.setTitleColor(.black, for: .normal)
        btn.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
        btn.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
        return btn
    }

    /// 设置返回按钮与 WebView 的约束关系
    func ko_applyBackButtonAndWebViewConstraints(_ backBtn: UIButton) {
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

    /// B1: 可选链管道，将 popGesture 作为中间值在链中传递
    func ko_requirePopGestureToFailWebPan() {
        navigationController?.interactivePopGestureRecognizer.map {
            ko_webView.scrollView.panGestureRecognizer.require(toFail: $0)
        }
    }

    /// C2: 工厂式创建进度条实例，配置与布局/注册分开处理
    func ko_setupProgressView() {
        ko_progressView = ko_makeProgressView()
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

    /// 工厂方法：创建并配置进度条外观
    func ko_makeProgressView() -> UIProgressView {
        let pv = UIProgressView(progressViewStyle: .bar)
        pv.progressTintColor = .systemBlue
        pv.trackTintColor = .clear
        pv.progress = 0.0
        return pv
    }

    /// A1: 将 elapsed 到 progress 的换算逻辑提取为独立方法，Timer 回调只负责状态流转
    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0

        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self = self, let startTime = self.ko_initialProgressStartTime else {
                timer.invalidate()
                return
            }
            let elapsed = Date().timeIntervalSince(startTime)
            let done = elapsed >= 1.0
            if done {
                if self.ko_progressView.progress < 0.2 {
                    self.ko_progressView.setProgress(0.2, animated: true)
                }
                self.ko_hasPassedInitialPhase = true
                timer.invalidate()
                self.ko_progressTimer = nil
            } else {
                let target = self.ko_initialPhaseProgress(elapsed: elapsed)
                if self.ko_progressView.progress < target {
                    self.ko_progressView.setProgress(target, animated: false)
                }
            }
        }
    }

    /// 初始阶段 elapsed → progress 的换算
    func ko_initialPhaseProgress(elapsed: TimeInterval) -> Float {
        return Float(elapsed / 1.0) * 0.2
    }

    /// E2: guard 提前返回反转原条件语义，降低嵌套层次
    func ko_updateProgressIfNeeded(_ newProgress: Float) {
        guard ko_progressView.progress < newProgress else { return }
        ko_progressView.setProgress(newProgress, animated: true)
    }

    /// A1: 用三元决策链替代 if-else if-else 结构，明确三个分支的优先级顺序
    func ko_handleEstimatedProgress(_ progress: Float) {
        let isFinished = progress >= 1.0
        let cappedProgress: Float = ko_hasPassedInitialPhase ? progress : min(progress, 0.3)
        if isFinished {
            ko_finishProgressAndHideBarSoon()
        } else {
            ko_updateProgressIfNeeded(cappedProgress)
        }
    }

    /// B3: 先取消旧任务再完成进度，最后调度隐藏，明确三步操作的时序依赖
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

    /// A2: 将"取消旧任务"聚合为前置操作，再顺序执行可见性和进度重置
    func ko_resetProgressForNewNavigation() {
        [ko_hideProgressWorkItem].compactMap { $0 }.forEach { $0.cancel() }
        ko_hideProgressWorkItem = nil
        ko_progressView.isHidden = false
        ko_progressView.progress = 0.0
        ko_startInitialProgress()
    }

    /// B1: 将清理操作收集为闭包数组，顺序执行，消除重复的 invalidate/cancel 调用模式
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
