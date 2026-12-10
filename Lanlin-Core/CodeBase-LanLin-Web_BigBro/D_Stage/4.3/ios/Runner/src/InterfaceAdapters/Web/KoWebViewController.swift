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

    /// KVO 路径到处理闭包的命令注册表（D2-事件驱动注册表，A2-策略分发替代 if-else）
    private var ko_kvoDispatchTable: [String: () -> Void] = [:]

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

        // A1-执行顺序重组：先通过命令队列构建阶段，再统一执行
        let webViewStage: () -> Void = { [weak self] in
            guard let self = self else { return }
            let config = KoWebConfiguration.ko_config()
            config.userContentController = self.ko_viewModel.ko_createUserContentController(self)
            self.ko_webView = KoWebView(frame: .zero, configuration: config)
            self.ko_webView.backgroundColor = .clear
            self.ko_webView.layer.shouldRasterize = false
            self.ko_webView.navigationDelegate = self.ko_navigationAdapter
            self.ko_webView.uiDelegate = self.ko_navigationAdapter
            self.ko_webView.allowsLinkPreview = false
            self.ko_webView.allowsBackForwardNavigationGestures = false
        }

        let scrollViewStage: () -> Void = { [weak self] in
            guard let self = self else { return }
            if #available(iOS 13.0, *) {
                self.ko_webView.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
            }
            self.ko_webView.scrollView.contentInsetAdjustmentBehavior = .never
            self.ko_webView.scrollView.showsVerticalScrollIndicator = false
            self.ko_webView.scrollView.showsHorizontalScrollIndicator = false
            self.ko_webView.scrollView.bounces = false
            self.ko_webView.scrollView.alwaysBounceVertical = false
            self.ko_webView.scrollView.panGestureRecognizer.cancelsTouchesInView = false
            self.ko_webView.scrollView.delaysContentTouches = false
            self.ko_webView.scrollView.isScrollEnabled = false
            self.ko_webView.scrollView.keyboardDismissMode = .none
        }

        let layoutStage: () -> Void = { [weak self] in
            guard let self = self else { return }
            self.ko_webView.load(URLRequest(url: self.ko_viewModel.ko_getInitialURL()))
            self.view.addSubview(self.ko_webView)
            self.ko_webView.snp.makeConstraints { make in
                make.edges.equalToSuperview()
            }
        }

        let overlayStage: () -> Void = { [weak self] in
            guard let self = self else { return }
            self.ko_launchView = UIImageView(image: self.ko_viewModel.ko_imageWithName(name: self.ko_webPresentation.ko_startupSplashImageAssetName()))
            self.ko_launchView!.contentMode = .scaleAspectFill
            self.ko_launchView!.frame = UIScreen.main.bounds
            self.view.addSubview(self.ko_launchView!)

            self.ko_progressView = KoProgressView(frame: .zero)
            self.ko_progressView?.backgroundColor = .clear
            self.view.addSubview(self.ko_progressView!)
            self.ko_progressView!.snp.makeConstraints { make in
                make.bottom.equalTo(self.view.safeAreaLayoutGuide).inset(60)
                make.height.equalTo(30)
                make.leading.trailing.equalToSuperview().inset(40)
            }
        }

        let observerStage: () -> Void = { [weak self] in
            guard let self = self else { return }
            self.ko_webView.scrollView.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
            self.ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
            self.ko_kvoDispatchTable["estimatedProgress"] = { [weak self] in
                guard let self = self else { return }
                self.ko_progressView?.ko_setProgress(progress: max(0, self.ko_webView.estimatedProgress - 0.05), animated: true)
            }
            self.ko_kvoDispatchTable["contentOffset"] = { [weak self] in
                guard let self = self else { return }
                guard self.ko_webView.scrollView.contentOffset.y != 0, !self.ko_viewModel.ko_isRestoringOffset else { return }
                self.ko_viewModel.ko_isRestoringOffset = true
                self.ko_webView.scrollView.setContentOffset(.zero, animated: false)
                self.ko_viewModel.ko_isRestoringOffset = false
            }
        }

        let gestureStage: () -> Void = { [weak self] in
            guard let self = self else { return }
            self.ko_edgePanGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(self.ko_handleEdgePan(_:)))
            self.ko_edgePanGesture!.edges = .left
            self.ko_edgePanGesture!.isEnabled = false
            self.ko_webView.addGestureRecognizer(self.ko_edgePanGesture!)
        }

        // A2-命令队列顺序执行各阶段
        [webViewStage, scrollViewStage, layoutStage, overlayStage, observerStage, gestureStage].forEach { $0() }
    }

    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        // C2-命令模式：将手势状态映射为动作命令
        let actionMap: [UIGestureRecognizer.State: () -> Void] = [
            .ended: { [weak self] in self?.ko_evaluateJavaScript("newTppClose();", completion: nil) }
        ]
        actionMap[recognizer.state]?()
    }

    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        // D2-依赖关系重组：通过配置闭包驱动手势状态
        let configure: (UIScreenEdgePanGestureRecognizer) -> Void = enable
            ? { gesture in
                gesture.edges = type ? .left : .right
                gesture.isEnabled = true
            }
            : { gesture in
                gesture.isEnabled = false
            }
        ko_edgePanGesture.map(configure)
    }

    /// KVO 回调经注册表分发（A2-策略分发替代 if-else 链）
    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey: Any]?, context: UnsafeMutableRawPointer?) {
        guard let keyPath = keyPath else { return }
        ko_kvoDispatchTable[keyPath]?()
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
        // D3-层次解耦：路由决策与执行分离，通过状态选择执行路径
        guard let js = ko_viewModel.ko_handleBind(info) else { return }
        let routes: [Bool: () -> Void] = [
            true: { [weak self] in self?.ko_evaluateJavaScript(js, completion: nil) },
            false: { [weak self] in self?.ko_jsWhenMoveToMain = js }
        ]
        routes[ko_didMoveToMain]?()
    }

    func ko_shellOnAppBecameActive() {
        // A1-执行顺序重组：副作用与脚本注入通过顺序元组驱动
        let steps: [() -> Void] = [
            { UIApplication.shared.isIdleTimerDisabled = true },
            { [weak self] in
                guard let self = self else { return }
                self.ko_evaluateJavaScript(self.ko_viewModel.ko_buildAppLifecycleScript(state: "resumed"), completion: nil)
            }
        ]
        steps.forEach { $0() }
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
        // C2-适配器模式：将系统状态通过适配闭包转换后注入
        let captureStateProvider: () -> Bool = { UIScreen.main.isCaptured }
        let scriptProvider: (Bool) -> String? = { [weak self] flag in
            self?.ko_viewModel.ko_buildScreenRecordingScript(isRecording: flag)
        }
        guard let script = scriptProvider(captureStateProvider()) else { return }
        ko_evaluateJavaScript(script, completion: nil)
    }

    func ko_shellOnKeyboardFrameChange(_ notification: Notification) {
        // D3-层次解耦：将通知解析、高度计算、延迟分发拆分为独立职责链
        let parsed = ko_parseKeyboardNotification(notification)
        guard let (height, duration) = parsed else { return }

        ko_webView.scrollView.setContentOffset(.zero, animated: false)

        let delay = height == 0 ? 0.1 : 0.0
        let effectiveDuration = height == 0 ? 0.0 : duration
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delay) { [weak self] in
            guard let self = self else { return }
            let jsScript = self.ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: effectiveDuration)
            self.ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }

    /// 解析键盘通知，返回 (height, duration) 元组
    private func ko_parseKeyboardNotification(_ notification: Notification) -> (CGFloat, Double)? {
        guard
            let userInfo = notification.userInfo,
            let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
            let window = UIApplication.shared.windows.first,
            let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return nil }
        return (window.frame.height - endFrame.origin.y, duration)
    }

    func ko_shellEmitNativeAction(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        // A2-调用方式变换：将结果构建与派发封装为命令闭包，再提交至主线程
        guard let jsString = ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else {
            return
        }
        let dispatchCommand: () -> Void = { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
        DispatchQueue.main.async(execute: dispatchCommand)
    }

    func ko_shellKeyWindowRootViewController() -> UIViewController? {
        // D2-依赖关系重组：通过提供者链按优先级解析根控制器
        let providers: [() -> UIViewController?] = ko_buildRootVCProviderChain()
        return providers.lazy.compactMap { $0() }.first
    }

    /// 按系统版本构建根控制器查找提供者链
    private func ko_buildRootVCProviderChain() -> [() -> UIViewController?] {
        var chain: [() -> UIViewController?] = []
        if #available(iOS 13.0, *) {
            chain.append({
                UIApplication.shared.connectedScenes
                    .compactMap { $0 as? UIWindowScene }
                    .flatMap { $0.windows }
                    .first(where: { $0.isKeyWindow })?.rootViewController
            })
        }
        chain.append({ UIApplication.shared.keyWindow?.rootViewController })
        return chain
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
