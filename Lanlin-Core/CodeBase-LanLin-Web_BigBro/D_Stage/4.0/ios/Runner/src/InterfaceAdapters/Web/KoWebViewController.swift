//
//  KoWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/22.
//

import UIKit
@preconcurrency import WebKit
import SnapKit

/// Web 主壳：编排端口与生命周期；具体 WebKit 装配、窗口解析、脚本投递拆至 `KoWebShell*` 协作类型以提高结构差异度。
class KoWebViewController: KoBaseViewController {

    let ko_webPresentation: KoWebPresentationDrivingPort
    let ko_rootNavigate: KoRootWindowNavigatingPort
    let ko_viewModel: KoWebViewModel

    var ko_bindMap: [String: Any]?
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
        self.ko_rootNavigate = compositionRoot as KoRootWindowNavigatingPort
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
        self.ko_rootNavigate = root as KoRootWindowNavigatingPort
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
            KoWebShellAmbientScriptPulses.ko_routeDeferredBindSurface(info, surface: self)
        }

        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_setupInitialUI()
        notif.ko_startObserving()
        ko_viewModel.ko_onEvaluateJS = { [weak self] script in
            guard let self = self else { return }
            KoWebShellInlineScriptCourier.ko_run(on: self.ko_webView, script: script, completion: nil)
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
        guard let web = ko_webView else { return }
        web.removeObserver(self, forKeyPath: "estimatedProgress")
        web.scrollView.removeObserver(self, forKeyPath: "contentOffset")
        web.configuration.userContentController.removeAllUserScripts()
        web.removeFromSuperview()
        web.stopLoading()
    }

    // MARK: - UI

    func ko_setupInitialUI() {
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = .black

        ko_webView = KoWebShellDocumentCanvasFactory.ko_materializeEmbeddedCanvas(
            scriptSink: ko_viewModel,
            bridgeRecipient: self,
            navigationConduit: ko_navigationAdapter,
            scrollOffsetObserver: self
        )
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }

        let chrome = KoWebShellDocumentCanvasFactory.ko_stageLaunchAndStripe(
            scriptSink: ko_viewModel,
            presentationTokens: ko_webPresentation,
            hostView: view,
            stripeInsetFromSafeBottom: 60,
            stripeHorizontalInset: 40
        )
        ko_launchView = chrome.0
        ko_progressView = chrome.1

        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)

        let edgePan = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        edgePan.edges = .left
        edgePan.isEnabled = false
        ko_webView.addGestureRecognizer(edgePan)
        ko_edgePanGesture = edgePan
    }

    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        if recognizer.state == .ended {
            ko_evaluateJavaScript(KoWebShellDocumentCanvasFactory.ko_edgePanDismissPayload, completion: nil)
        }
    }

    func ko_updateEdgePanGesture(enable: Bool, leftEdge: Bool) {
        if enable {
            ko_edgePanGesture?.edges = leftEdge ? .left : .right
            ko_edgePanGesture?.isEnabled = true
        } else {
            ko_edgePanGesture?.isEnabled = false
        }
    }

    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey: Any]?, context: UnsafeMutableRawPointer?) {
        if keyPath == "estimatedProgress" {
            ko_progressView?.ko_setProgress(progress: max(0, ko_webView.estimatedProgress - 0.05), animated: true)
        } else if keyPath == "contentOffset" {
            guard ko_webView.scrollView.contentOffset.y != 0, !ko_viewModel.ko_isRestoringOffset else {
                return
            }
            ko_viewModel.ko_isRestoringOffset = true
            ko_webView.scrollView.setContentOffset(.zero, animated: false)
            ko_viewModel.ko_isRestoringOffset = false
        }
    }

    func ko_evaluateJavaScript(_ script: String, completion: (() -> Void)?) {
        KoWebShellInlineScriptCourier.ko_run(on: ko_webView, script: script, completion: completion)
    }
}

// MARK: - 供通知适配器 / Bridge 适配器回调

extension KoWebViewController {

    func ko_shellHandleBindMap(_ info: [String: Any]) {
        KoWebShellAmbientScriptPulses.ko_routeDeferredBindSurface(info, surface: self)
    }

    func ko_shellOnAppBecameActive() {
        KoWebShellAmbientScriptPulses.ko_pulseForegroundResume(on: self)
    }

    func ko_shellOnAppEnteredBackground() {
        KoWebShellAmbientScriptPulses.ko_pulseBackgroundPause(on: self)
    }

    func ko_shellOnScreenshotTaken() {
        KoWebShellAmbientScriptPulses.ko_pulseScreenshotSignal(on: self)
    }

    func ko_shellOnScreenRecordingChanged() {
        KoWebShellAmbientScriptPulses.ko_pulseCapturePipelineChange(on: self)
    }

    func ko_shellOnKeyboardFrameChange(_ notification: Notification) {
        KoWebShellKeyboardTelemetryChannel.ko_applyKeyboardFrameNotification(notification, on: self)
    }

    func ko_shellEmitNativeAction(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        KoWebShellAmbientScriptPulses.ko_pulseNativeActionEnvelope(
            action: action,
            code: code,
            actionId: actionId,
            extraData: extraData,
            surface: self
        )
    }

    func ko_shellKeyWindowRootViewController() -> UIViewController? {
        KoWebShellForegroundWindowLocator.ko_resolveKeyWindow()?.rootViewController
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
