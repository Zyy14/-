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
        ko_bridgeHostAdapter = KoWebBridgeHostUIKitAdapter(shell: self)
        ko_navigationAdapter = KoWebShellNavigationAdapter()
        ko_navigationAdapter.ko_shellOwner = self
        let notif = KoWebShellNotificationAdapter()
        notif.ko_shellOwner = self
        ko_notificationAdapter = notif

        ko_webPresentation.ko_webShellViewDidLoad()
        ko_shellOrchestrator = KoWebShellMessageOrchestrator(
            host: ko_bridgeHostAdapter,
            webPresentation: ko_webPresentation,
            webViewModel: ko_viewModel
        )

        if let info = ko_bindMap {
            ko_shellHandleBindMap(info)
        }

        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_setupInitialUI()
        notif.ko_startObserving()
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
        /* 原实现保留：
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = .black
        let config = KoWebConfiguration.ko_config()
        ...单块线性初始化...
        */
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = .black
        ko_mountWebView()
        ko_mountOverlayViews()
        ko_registerEdgePanGesture()
    }

    /// 构建并挂载 WebView，完成滚动行为锁定与 KVO 注册
    private func ko_mountWebView() {
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
        let webView = KoWebView(frame: .zero, configuration: config)
        webView.backgroundColor = .clear
        webView.layer.shouldRasterize = false
        webView.navigationDelegate = ko_navigationAdapter
        webView.uiDelegate = ko_navigationAdapter
        ko_applyScrollBehavior(to: webView)
        webView.allowsLinkPreview = false
        webView.allowsBackForwardNavigationGestures = false
        webView.load(URLRequest(url: ko_viewModel.ko_getInitialURL()))
        view.addSubview(webView)
        webView.snp.makeConstraints { make in make.edges.equalToSuperview() }
        webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
        ko_webView = webView
    }

    /// 对 scrollView 应用全量锁定配置并注册 contentOffset KVO
    private func ko_applyScrollBehavior(to webView: KoWebView) {
        let sv = webView.scrollView
        if #available(iOS 13.0, *) { sv.automaticallyAdjustsScrollIndicatorInsets = false }
        sv.contentInsetAdjustmentBehavior = .never
        sv.showsVerticalScrollIndicator = false
        sv.showsHorizontalScrollIndicator = false
        sv.bounces = false
        sv.alwaysBounceVertical = false
        sv.panGestureRecognizer.cancelsTouchesInView = false
        sv.delaysContentTouches = false
        sv.isScrollEnabled = false
        sv.keyboardDismissMode = .none
        sv.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
    }

    /// 挂载启动图与进度条覆盖层
    private func ko_mountOverlayViews() {
        let splashImage = ko_viewModel.ko_imageWithName(name: ko_webPresentation.ko_startupSplashImageAssetName())
        let launch = UIImageView(image: splashImage)
        launch.contentMode = .scaleAspectFill
        launch.frame = UIScreen.main.bounds
        view.addSubview(launch)
        ko_launchView = launch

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

    /// 注册左边缘滑动手势（默认禁用）
    private func ko_registerEdgePanGesture() {
        let gesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        gesture.edges = .left
        gesture.isEnabled = false
        ko_webView.addGestureRecognizer(gesture)
        ko_edgePanGesture = gesture
    }

    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        /* 原实现保留：
        if recognizer.state == .ended {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
        */
        guard recognizer.state == .ended else { return }
        ko_evaluateJavaScript("newTppClose();", completion: nil)
    }

    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        /* 原实现保留：
        if enable {
            ko_edgePanGesture?.edges = type ? .left : .right
            ko_edgePanGesture?.isEnabled = true
        } else {
            ko_edgePanGesture?.isEnabled = false
        }
        */
        let edgeMap: [Bool: UIRectEdge] = [true: .left, false: .right]
        ko_edgePanGesture?.isEnabled = enable
        if enable { ko_edgePanGesture?.edges = edgeMap[type] ?? .left }
    }

    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey: Any]?, context: UnsafeMutableRawPointer?) {
        /* 原实现保留：
        if keyPath == "estimatedProgress" { ... }
        else if keyPath == "contentOffset" { ... }
        */
        let handlers: [String: () -> Void] = [
            "estimatedProgress": { [weak self] in
                guard let self = self else { return }
                self.ko_progressView?.ko_setProgress(progress: max(0, self.ko_webView.estimatedProgress - 0.05), animated: true)
            },
            "contentOffset": { [weak self] in
                guard let self = self,
                      self.ko_webView.scrollView.contentOffset.y != 0,
                      !self.ko_viewModel.ko_isRestoringOffset else { return }
                self.ko_viewModel.ko_isRestoringOffset = true
                self.ko_webView.scrollView.setContentOffset(.zero, animated: false)
                self.ko_viewModel.ko_isRestoringOffset = false
            }
        ]
        keyPath.flatMap { handlers[$0] }?()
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
        /* 原实现保留：
        if let js = ko_viewModel.ko_handleBind(info) {
            if ko_didMoveToMain { ko_evaluateJavaScript(js, ...) }
            else { ko_jsWhenMoveToMain = js }
        }
        */
        guard let js = ko_viewModel.ko_handleBind(info) else { return }
        let executor: () -> Void = ko_didMoveToMain
            ? { self.ko_evaluateJavaScript(js, completion: nil) }
            : { self.ko_jsWhenMoveToMain = js }
        executor()
    }

    func ko_shellOnAppBecameActive() {
        /* 原实现保留：
        UIApplication.shared.isIdleTimerDisabled = true
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: "resumed")
        ko_evaluateJavaScript(jsScript, completion: nil)
        */
        [UIApplication.shared].forEach { $0.isIdleTimerDisabled = true }
        ko_evaluateJavaScript(ko_viewModel.ko_buildAppLifecycleScript(state: "resumed"), completion: nil)
    }

    func ko_shellOnAppEnteredBackground() {
        ko_evaluateJavaScript(ko_viewModel.ko_buildAppLifecycleScript(state: "paused"), completion: nil)
    }

    func ko_shellOnScreenshotTaken() {
        ko_evaluateJavaScript(ko_viewModel.ko_buildScreenshotScript(), completion: nil)
    }

    func ko_shellOnScreenRecordingChanged() {
        /* 原实现保留：
        let isRecording = UIScreen.main.isCaptured
        let jsScript = ko_viewModel.ko_buildScreenRecordingScript(isRecording: isRecording)
        ko_evaluateJavaScript(jsScript, completion: nil)
        */
        ko_evaluateJavaScript(ko_viewModel.ko_buildScreenRecordingScript(isRecording: UIScreen.main.isCaptured), completion: nil)
    }

    func ko_shellOnKeyboardFrameChange(_ notification: Notification) {
        /* 原实现保留：
        guard let userInfo = notification.userInfo,
              let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let window = UIApplication.shared.windows.first,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return }
        let height = window.frame.height - endFrame.origin.y
        ...
        */
        guard let ctx = ko_resolveKeyboardContext(from: notification) else { return }
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        let delay = ctx["height"] as! CGFloat == 0 ? 0.1 : 0.0
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self = self else { return }
            let h = ctx["height"] as! CGFloat
            let d = ctx["duration"] as! Double
            self.ko_evaluateJavaScript(self.ko_viewModel.ko_buildKeyboardInsetScript(height: h, duration: h == 0 ? 0 : d), completion: nil)
        }
    }

    /// 从通知中提取键盘高度与动画时长，返回 nil 表示信息不完整
    private func ko_resolveKeyboardContext(from notification: Notification) -> [String: Any]? {
        guard let userInfo = notification.userInfo,
              let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let window = UIApplication.shared.windows.first,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return nil }
        return ["height": window.frame.height - endFrame.origin.y, "duration": duration]
    }

    func ko_shellEmitNativeAction(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        /* 原实现保留：
        guard let jsString = ko_viewModel.ko_buildNativeActionResult(...) else { return }
        DispatchQueue.main.async { self?.ko_evaluateJavaScript(jsString, ...) }
        */
        ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData)
            .map { js in DispatchQueue.main.async { [weak self] in self?.ko_evaluateJavaScript(js, completion: nil) } }
    }

    func ko_shellKeyWindowRootViewController() -> UIViewController? {
        /* 原实现保留：
        if #available(iOS 13.0, *) {
            if let sceneRoot = UIApplication.shared.connectedScenes...first(where: { $0.isKeyWindow })?.rootViewController {
                return sceneRoot
            }
        }
        return UIApplication.shared.keyWindow?.rootViewController
        */
        if #available(iOS 13.0, *) {
            let sceneVC = UIApplication.shared.connectedScenes
                .compactMap { $0 as? UIWindowScene }
                .flatMap { $0.windows }
                .first(where: { $0.isKeyWindow })
                .flatMap { $0.rootViewController }
            if sceneVC != nil { return sceneVC }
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
