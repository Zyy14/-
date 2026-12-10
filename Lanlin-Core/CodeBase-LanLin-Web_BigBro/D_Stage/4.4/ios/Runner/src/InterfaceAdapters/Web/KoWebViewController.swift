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

    /// KVO 路径对应处理器表：keyPath → 处理闭包
    private lazy var ko_kvoHandlerTable: [String: () -> Void] = {
        return [
            "estimatedProgress": { [weak self] in
                guard let self = self else { return }
                self.ko_progressView?.ko_setProgress(
                    progress: max(0, self.ko_webView.estimatedProgress - 0.05),
                    animated: true
                )
            },
            "contentOffset": { [weak self] in
                guard let self = self else { return }
                guard self.ko_webView.scrollView.contentOffset.y != 0,
                      !self.ko_viewModel.ko_isRestoringOffset else { return }
                self.ko_viewModel.ko_isRestoringOffset = true
                self.ko_webView.scrollView.setContentOffset(.zero, animated: false)
                self.ko_viewModel.ko_isRestoringOffset = false
            }
        ]
    }()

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
        
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = .black
        ko_mountWebViewStage()
        ko_mountOverlayStage()
        ko_mountObservationStage()
    }

    /// 阶段一：构建并挂载 WebView
    private func ko_mountWebViewStage() {
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
        ko_webView = KoWebView(frame: .zero, configuration: config)
        ko_webView.backgroundColor = .clear
        ko_webView.layer.shouldRasterize = false
        ko_webView.navigationDelegate = ko_navigationAdapter
        ko_webView.uiDelegate = ko_navigationAdapter
        ko_applyScrollViewPolicy(ko_webView.scrollView)
        ko_webView.allowsLinkPreview = false
        ko_webView.allowsBackForwardNavigationGestures = false
        ko_webView.load(URLRequest(url: ko_viewModel.ko_getInitialURL()))
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }

    /// 阶段二：挂载启动图、进度条覆盖层
    private func ko_mountOverlayStage() {
        let splashImage = ko_viewModel.ko_imageWithName(name: ko_webPresentation.ko_startupSplashImageAssetName())
        ko_launchView = UIImageView(image: splashImage)
        ko_launchView!.contentMode = .scaleAspectFill
        ko_launchView!.frame = UIScreen.main.bounds
        view.addSubview(ko_launchView!)

        ko_progressView = KoProgressView(frame: .zero)
        ko_progressView?.backgroundColor = .clear
        view.addSubview(ko_progressView!)
        ko_progressView!.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
    }

    /// 阶段三：注册 KVO 观察与手势
    private func ko_mountObservationStage() {
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)

        let gesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        gesture.edges = .left
        gesture.isEnabled = false
        ko_webView.addGestureRecognizer(gesture)
        ko_edgePanGesture = gesture
    }

    /// 通过策略表集中应用 ScrollView 的全部配置项
    private func ko_applyScrollViewPolicy(_ scrollView: UIScrollView) {
        if #available(iOS 13.0, *) {
            scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        }
        let sv = scrollView
        let boolPolicies: [(ReferenceWritableKeyPath<UIScrollView, Bool>, Bool)] = [
            (\.showsVerticalScrollIndicator,   false),
            (\.showsHorizontalScrollIndicator, false),
            (\.bounces,                        false),
            (\.alwaysBounceVertical,           false),
            (\.delaysContentTouches,           false),
            (\.isScrollEnabled,                false)
        ]
        boolPolicies.forEach { sv[keyPath: $0.0] = $0.1 }
        scrollView.contentInsetAdjustmentBehavior = .never
        scrollView.panGestureRecognizer.cancelsTouchesInView = false
        scrollView.keyboardDismissMode = .none
        scrollView.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
    }

    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        guard recognizer.state == .ended else { return }
        ko_evaluateJavaScript("newTppClose();", completion: nil)
    }

    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        
        let edgeMap: [Bool: UIRectEdge] = [true: .left, false: .right]
        if enable {
            ko_edgePanGesture?.edges = edgeMap[type] ?? .left
        }
        ko_edgePanGesture?.isEnabled = enable
    }

    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey: Any]?, context: UnsafeMutableRawPointer?) {
        
        guard let key = keyPath, let handler = ko_kvoHandlerTable[key] else { return }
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
        let executeImmediately = ko_didMoveToMain
        let deferred = { self.ko_jsWhenMoveToMain = js }
        let immediate = { self.ko_evaluateJavaScript(js, completion: nil) }
        executeImmediately ? immediate() : deferred()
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
        
        guard let params = ko_extractKeyboardParams(from: notification) else { return }
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        let delay: Double = params.height == 0 ? 0.1 : 0
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self = self else { return }
            let insetDuration = params.height == 0 ? 0.0 : params.duration
            let jsScript = self.ko_viewModel.ko_buildKeyboardInsetScript(height: params.height, duration: insetDuration)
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
            let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
            let keyWindow = scenes.flatMap { $0.windows }.first(where: { $0.isKeyWindow })
            if let root = keyWindow?.rootViewController {
                return root
            }
        }
        return UIApplication.shared.keyWindow?.rootViewController
    }

    /// 从通知中提取键盘参数，返回 (height, duration) 元组
    private func ko_extractKeyboardParams(from notification: Notification) -> (height: CGFloat, duration: Double)? {
        guard
            let userInfo = notification.userInfo,
            let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
            let window = UIApplication.shared.windows.first,
            let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return nil }
        let height = window.frame.height - endFrame.origin.y
        return (height, duration)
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
