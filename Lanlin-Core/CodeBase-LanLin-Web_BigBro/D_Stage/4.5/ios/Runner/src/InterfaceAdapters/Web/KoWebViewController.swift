//
//  KoWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/22.
//

import UIKit
@preconcurrency import WebKit
import SVProgressHUD
import SnapKit

/// Web 主壳视图控制器：装配 WebView、KVO 与生命周期；H5 能力经 `KoWebBridgeHostUIKitAdapter` 对 `KoWebShellMessageOrchestrator` 暴露端口。
class KoWebViewController: KoBaseViewController {

    let ko_webPresentation: KoWebPresentationDrivingPort
    let ko_rootNavigate: KoRootWindowNavigatingPort
    let ko_viewModel: KoWebViewModel

    public var ko_bindMap: [String: Any]?
    var ko_webView: KoWebView!

    var ko_progressView: KoProgressView?
    var ko_launchView: UIImageView?

    var ko_didMoveToMain = false
    var ko_jsWhenMoveToMain: String?

    var ko_edgePanGesture: UIScreenEdgePanGestureRecognizer?

    private var ko_shellOrchestrator: KoWebShellMessageOrchestrator!
    private var ko_bridgeHostAdapter: KoWebBridgeHostUIKitAdapter!
    private var ko_navigationAdapter: KoWebShellNavigationAdapter!
    private var ko_notificationAdapter: KoWebShellNotificationAdapter?

    /// KVO key → handler 闭包注册表，替代 if-else 分支派发
    private var ko_kvoHandlers: [String: () -> Void] = [:]

    init(compositionRoot: KoCompositionRoot, nibName nibNameOrNil: String?, bundle nibBundleOrNil: Bundle?) {
        self.ko_webPresentation = compositionRoot.ko_webPresentationDrivingPort
        self.ko_rootNavigate = compositionRoot.ko_rootWindowNavigatingPort
        self.ko_viewModel = KoWebViewModel(
            scriptBuilder: compositionRoot.ko_webScriptInjectionBuilder,
            jsCallbackBuilder: compositionRoot.ko_webJavaScriptCallbackBuilder,
            nativeService: compositionRoot.ko_webNativeCapabilityService,
            appShellBridge: compositionRoot.ko_webShellSimpleWebAfPort
        )
        super.init(nibName: nibNameOrNil, bundle: nibBundleOrNil)
    }

    convenience init(compositionRoot: KoCompositionRoot) {
        self.init(compositionRoot: compositionRoot, nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        guard let root = (UIApplication.shared.delegate as? AppDelegate)?.ko_compositionRoot else {
            return nil
        }
        self.ko_webPresentation = root.ko_webPresentationDrivingPort
        self.ko_rootNavigate = root.ko_rootWindowNavigatingPort
        self.ko_viewModel = KoWebViewModel(
            scriptBuilder: root.ko_webScriptInjectionBuilder,
            jsCallbackBuilder: root.ko_webJavaScriptCallbackBuilder,
            nativeService: root.ko_webNativeCapabilityService,
            appShellBridge: root.ko_webShellSimpleWebAfPort
        )
        super.init(coder: coder)
    }

    // MARK: - Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()
        ko_assembleAdapters()
        ko_assembleOrchestrator()
        ko_applyPendingBindIfNeeded()
        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_setupInitialUI()
        ko_notificationAdapter?.ko_startObserving()
        ko_viewModel.ko_onEvaluateJS = { [weak self] script in
            self?.ko_evaluateJavaScript(script, completion: nil)
        }
        ko_viewModel.ko_prepareConversion()
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        UIApplication.shared.isIdleTimerDisabled = true
    }

    deinit {
        ko_notificationAdapter?.ko_stopObserving()
        ko_webPresentation.ko_webShellDeinitCleanup()
        ko_webView.removeObserver(self, forKeyPath: "estimatedProgress")
        ko_webView.scrollView.removeObserver(self, forKeyPath: "contentOffset")
        ko_webView.configuration.userContentController.removeAllUserScripts()
        ko_webView.removeFromSuperview()
        ko_webView.stopLoading()
    }

    // MARK: - UI

    func ko_setupInitialUI() {
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = .black

        let webView = ko_buildWebView()
        ko_webView = webView
        view.addSubview(webView)
        webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }

        ko_mountOverlayViews()
        ko_registerKVOHandlers()

        ko_webView.scrollView.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
        ko_webView.load(URLRequest(url: ko_viewModel.ko_getInitialURL()))
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)

        let pan = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        pan.edges = .left
        pan.isEnabled = false
        ko_webView.addGestureRecognizer(pan)
        ko_edgePanGesture = pan
    }

    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        if recognizer.state == .ended {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
    }

    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        let edgeMap: [Bool: UIRectEdge] = [true: .left, false: .right]
        guard enable else {
            ko_edgePanGesture?.isEnabled = false
            return
        }
        ko_edgePanGesture?.edges = edgeMap[type] ?? .left
        ko_edgePanGesture?.isEnabled = true
    }

    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey: Any]?, context: UnsafeMutableRawPointer?) {
        guard let key = keyPath, let handler = ko_kvoHandlers[key] else { return }
        handler()
    }

    func ko_evaluateJavaScript(_ script: String, completion: (() -> Void)?) {
        let selectorString = "evaluateJavaScript:completionHandler:"
        let selector = NSSelectorFromString(selectorString)
        if ko_webView.responds(to: selector), let imp = ko_webView.method(for: selector) {
            typealias FuncType = @convention(c) (AnyObject, Selector, String, @escaping (Any?, Error?) -> Void) -> Void
            let function = unsafeBitCast(imp, to: FuncType.self)
            function(ko_webView, selector, script) { _, _ in
                completion?()
            }
        }
    }
}

// MARK: - 供通知适配器 / Bridge 适配器回调

extension KoWebViewController {

    func ko_shellHandleBindMap(_ info: [String: Any]) {
        guard let js = ko_viewModel.ko_handleBind(info) else { return }
        let deliver: (String) -> Void = ko_didMoveToMain
            ? { [weak self] s in self?.ko_evaluateJavaScript(s, completion: nil) }
            : { [weak self] s in self?.ko_jsWhenMoveToMain = s }
        deliver(js)
    }

    func ko_shellOnAppBecameActive() {
        UIApplication.shared.isIdleTimerDisabled = true
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: "resumed")
        ko_evaluateJavaScript(jsScript, completion: nil)
    }

    func ko_shellOnAppEnteredBackground() {
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: "paused")
        ko_evaluateJavaScript(jsScript, completion: nil)
    }

    func ko_shellOnScreenshotTaken() {
        let jsScript = ko_viewModel.ko_buildScreenshotScript()
        ko_evaluateJavaScript(jsScript, completion: nil)
    }

    func ko_shellOnScreenRecordingChanged() {
        let isRecording = UIScreen.main.isCaptured
        let jsScript = ko_viewModel.ko_buildScreenRecordingScript(isRecording: isRecording)
        ko_evaluateJavaScript(jsScript, completion: nil)
    }

    func ko_shellOnKeyboardFrameChange(_ notification: Notification) {
        guard let p = ko_extractKeyboardParams(from: notification),
              let height = p["height"] as? CGFloat,
              let duration = p["duration"] as? Double else { return }
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        let delay = height == 0 ? 0.1 : 0.0
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delay) { [weak self] in
            guard let self = self else { return }
            let jsScript = self.ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: height == 0 ? 0 : duration)
            self.ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }

    func ko_shellEmitNativeAction(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        guard let jsString = ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else {
            return
        }
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
    }

    func ko_shellKeyWindowRootViewController() -> UIViewController? {
        if #available(iOS 13.0, *) {
            let scenes = UIApplication.shared.connectedScenes
            let windowScenes = scenes.compactMap { $0 as? UIWindowScene }
            let allWindows = windowScenes.flatMap { $0.windows }
            if let root = allWindows.first(where: { $0.isKeyWindow })?.rootViewController {
                return root
            }
        }
        return UIApplication.shared.keyWindow?.rootViewController
    }
}

// MARK: - WKScriptMessageHandler

extension KoWebViewController: WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        DispatchQueue.main.async { [weak self] in
            self?.ko_shellOrchestrator.ko_handleScriptMessage(name: message.name, body: message.body)
        }
    }
}

// MARK: - Private Assembly

private extension KoWebViewController {

    /// 装配所有适配器并绑定 owner
    func ko_assembleAdapters() {
        ko_bridgeHostAdapter = KoWebBridgeHostUIKitAdapter(shell: self)

        let nav = KoWebShellNavigationAdapter()
        nav.ko_shellOwner = self
        ko_navigationAdapter = nav

        let notif = KoWebShellNotificationAdapter()
        notif.ko_shellOwner = self
        ko_notificationAdapter = notif
    }

    /// 装配消息编排器并通知表现层
    func ko_assembleOrchestrator() {
        ko_webPresentation.ko_webShellViewDidLoad()
        ko_shellOrchestrator = KoWebShellMessageOrchestrator(
            host: ko_bridgeHostAdapter,
            webPresentation: ko_webPresentation,
            webViewModel: ko_viewModel
        )
    }

    /// 若存在待处理 bindMap 则触发处理
    func ko_applyPendingBindIfNeeded() {
        ko_bindMap.map { ko_shellHandleBindMap($0) }
    }

    /// 外观方法：构建并完整配置 KoWebView（不含 load，由调用方在 KVO 注册后发起）
    func ko_buildWebView() -> KoWebView {
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
        let webView = KoWebView(frame: .zero, configuration: config)
        webView.backgroundColor = .clear
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = ko_navigationAdapter
        webView.uiDelegate = ko_navigationAdapter
        webView.allowsLinkPreview = false
        webView.allowsBackForwardNavigationGestures = false
        ko_applyScrollViewPolicy(to: webView.scrollView)
        return webView
    }

    /// 批量施加 ScrollView 约束策略
    func ko_applyScrollViewPolicy(to scrollView: UIScrollView) {
        if #available(iOS 13.0, *) {
            scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        }
        scrollView.contentInsetAdjustmentBehavior = .never
        scrollView.showsVerticalScrollIndicator = false
        scrollView.showsHorizontalScrollIndicator = false
        scrollView.bounces = false
        scrollView.alwaysBounceVertical = false
        scrollView.panGestureRecognizer.cancelsTouchesInView = false
        scrollView.delaysContentTouches = false
        scrollView.isScrollEnabled = false
        scrollView.keyboardDismissMode = .none
    }

    /// 挂载启动图与进度条覆盖层
    func ko_mountOverlayViews() {
        let splashImage = ko_viewModel.ko_imageWithName(name: ko_webPresentation.ko_startupSplashImageAssetName())
        let launchView = UIImageView(image: splashImage)
        launchView.contentMode = .scaleAspectFill
        launchView.frame = UIScreen.main.bounds
        view.addSubview(launchView)
        ko_launchView = launchView

        let progress = KoProgressView(frame: .zero)
        progress.backgroundColor = .clear
        view.addSubview(progress)
        progress.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
        ko_progressView = progress
    }

    /// 注册 KVO key → 处理闭包的分发表
    func ko_registerKVOHandlers() {
        ko_kvoHandlers["estimatedProgress"] = { [weak self] in
            guard let self = self else { return }
            self.ko_progressView?.ko_setProgress(progress: max(0, self.ko_webView.estimatedProgress - 0.05), animated: true)
        }
        ko_kvoHandlers["contentOffset"] = { [weak self] in
            guard let self = self else { return }
            guard self.ko_webView.scrollView.contentOffset.y != 0, !self.ko_viewModel.ko_isRestoringOffset else { return }
            self.ko_viewModel.ko_isRestoringOffset = true
            self.ko_webView.scrollView.setContentOffset(.zero, animated: false)
            self.ko_viewModel.ko_isRestoringOffset = false
        }
    }

    /// 从键盘通知中聚合参数为 map，替代多重 guard 展开
    func ko_extractKeyboardParams(from notification: Notification) -> [String: Any]? {
        guard
            let userInfo = notification.userInfo,
            let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
            let window = UIApplication.shared.windows.first,
            let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return nil }
        let height = window.frame.height - endFrame.origin.y
        return ["height": height, "duration": duration]
    }
}
