//
//  KoWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/22.
//

import UIKit
@preconcurrency import WebKit
import SVProgressHUD
import SafariServices.SFSafariViewController
import StoreKit.SKStoreReviewController

class KoWebView: WKWebView {
    override var inputAccessoryView: UIView? {
        return nil
    }
}

class KoWeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    weak var delegate: WKScriptMessageHandler?
    
    init(delegate: WKScriptMessageHandler) {
        self.delegate = delegate
    }
    
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        delegate?.userContentController(userContentController, didReceive: message)
    }
}

class KoWebViewController: KoBaseViewController {
    private let ko_container = KoDependencyContainer.default
    public var ko_bindMap: [String:Any]?
    var ko_webView: KoWebView!
    
    var ko_progressView: KoProgressView?
    
    var ko_launchView: UIImageView?
    
    var ko_didMoveToMain = false
    var ko_jsWhenMoveToMain: String?
    
    fileprivate var ko_edgePanGesture: UIScreenEdgePanGestureRecognizer?
    
    fileprivate var ko_viewModel = KoWebViewModel()
    
    override func viewDidLoad() {
        super.viewDidLoad()
        KoApp.default.ko_inWeb = true
        
        ko_container.ko_iapService.ko_start()
        
        if let info = ko_bindMap {
            ko_handleBind(info)
        }
        
        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_setupInitialUI()
        ko_setupNotifications()
        ko_viewModel.ko_onEvaluateJS = { [weak self] script in
            self?.ko_evaluateJavaScript(script, completion: nil)
        }
        ko_viewModel.ko_prepareConversion()
        
        UNUserNotificationCenter.current().delegate = self
    }
    
    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        UIApplication.shared.isIdleTimerDisabled = true
    }
    
    deinit {
        KoApp.default.ko_inWeb = false
        NotificationCenter.default.removeObserver(self)
        ko_webView.removeObserver(self, forKeyPath: "estimatedProgress")
        ko_webView.scrollView.removeObserver(self, forKeyPath: "contentOffset")
        ko_webView.configuration.userContentController.removeAllUserScripts()
        ko_webView.removeFromSuperview()
        ko_webView.stopLoading()
    }
    
    /// 初始化用户界面和组件
    func ko_setupInitialUI() {
        let setupSteps: [(KoWebViewController) -> Void] = [
            { vc in
                UIApplication.shared.isIdleTimerDisabled = true
                vc.view.backgroundColor = .black
            },
            { vc in
                vc.ko_setupWebView()
            },
            { vc in
                vc.ko_setupLaunchView()
            },
            { vc in
                vc.ko_setupProgressView()
            },
            { vc in
                vc.ko_setupObserversAndGestures()
            }
        ]
        var stepIndex = 0
        while stepIndex < setupSteps.count {
            let step = setupSteps[stepIndex]
            step(self)
            stepIndex = stepIndex + 1
        }
    }
    
    /// Setup web view
    private func ko_setupWebView() {
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
        ko_webView = KoWebView(frame: .zero, configuration: config)
        let webViewSetupOperations: [(KoWebView) -> Void] = [
            { webView in
                webView.backgroundColor = .clear
                webView.layer.shouldRasterize = false
            },
            { webView in
                webView.navigationDelegate = self
                webView.uiDelegate = self
            },
            { webView in
                if #available(iOS 13.0, *) {
                    webView.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
                }
            },
            { webView in
                let scrollView = webView.scrollView
                scrollView.contentInsetAdjustmentBehavior = .never
                scrollView.showsVerticalScrollIndicator = false
                scrollView.showsHorizontalScrollIndicator = false
                scrollView.bounces = false
                scrollView.alwaysBounceVertical = false
            },
            { webView in
                let scrollView = webView.scrollView
                scrollView.panGestureRecognizer.cancelsTouchesInView = false
                scrollView.delaysContentTouches = false
                scrollView.isScrollEnabled = false
                scrollView.keyboardDismissMode = .none
            },
            { webView in
                webView.scrollView.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
            },
            { webView in
                webView.allowsLinkPreview = false
                webView.allowsBackForwardNavigationGestures = false
            },
            { webView in
                let initialURL = self.ko_viewModel.ko_getInitialURL()
                let request = URLRequest(url: initialURL)
                webView.load(request)
            }
        ]
        var opIndex = 0
        while opIndex < webViewSetupOperations.count {
            let operation = webViewSetupOperations[opIndex]
            operation(ko_webView)
            opIndex = opIndex + 1
        }
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }
    
    /// Setup launch view
    private func ko_setupLaunchView() {
        let appInstance = KoApp.default
        let imageName = appInstance.ko_bStartupBgName
        let launchImage = ko_viewModel.ko_imageWithName(name: imageName)
        ko_launchView = UIImageView(image: launchImage)
        ko_launchView!.contentMode = .scaleAspectFill
        ko_launchView!.frame = UIScreen.main.bounds
        view.addSubview(ko_launchView!)
    }
    
    /// Setup progress view
    private func ko_setupProgressView() {
        ko_progressView = KoProgressView(frame: .zero)
        ko_progressView?.backgroundColor = .clear
        view.addSubview(ko_progressView!)
        ko_progressView!.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
    }
    
    /// Setup observers and gestures
    private func ko_setupObserversAndGestures() {
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
        ko_edgePanGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        ko_edgePanGesture!.edges = .left
        ko_edgePanGesture!.isEnabled = false
        ko_webView.addGestureRecognizer(ko_edgePanGesture!)
    }
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        let stateHandlers: [(UIGestureRecognizer.State, () -> Void)] = [
            (.ended, {
                self.ko_evaluateJavaScript("newTppClose();", completion: nil)
            })
        ]
        var handlerIndex = 0
        while handlerIndex < stateHandlers.count {
            let handler = stateHandlers[handlerIndex]
            let targetState = handler.0
            let action = handler.1
            if recognizer.state == targetState {
                action()
            }
            handlerIndex = handlerIndex + 1
        }
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        let commandExecutors: [(Bool, Bool, UIScreenEdgePanGestureRecognizer?) -> Bool] = [
            { isEnabled, edgeType, gesture in
                if isEnabled {
                    let edgeSide: UIRectEdge = edgeType ? .left : .right
                    gesture?.edges = edgeSide
                    gesture?.isEnabled = true
                    return true
                }
                return false
            },
            { _, _, gesture in
                gesture?.isEnabled = false
                return true
            }
        ]
        var executorIndex = 0
        var executed = false
        while executorIndex < commandExecutors.count && !executed {
            let executor = commandExecutors[executorIndex]
            executed = executor(enable, type, ko_edgePanGesture)
            executorIndex = executorIndex + 1
        }
    }
    
    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        if keyPath == "estimatedProgress" {
            ko_progressView?.ko_setProgress(progress:max(0, ko_webView.estimatedProgress - 0.05), animated: true)
        } else if keyPath == "contentOffset" {
            guard ko_webView.scrollView.contentOffset.y != 0, !ko_viewModel.ko_isRestoringOffset else {
                return
            }
            ko_viewModel.ko_isRestoringOffset = true
            ko_webView.scrollView.setContentOffset(.zero, animated: false)
            ko_viewModel.ko_isRestoringOffset = false
        }
    }
    
    /// 执行JavaScript脚本
    func ko_evaluateJavaScript(_ script: String, completion: ( () -> Void)?) {
        let executionSteps: [() -> Bool] = [
            {
                let selectorString = "evaluateJavaScript:completionHandler:"
                let selector = NSSelectorFromString(selectorString)
                let respondsToSelector = self.ko_webView.responds(to: selector)
                if respondsToSelector {
                    let methodImplementation = self.ko_webView.method(for: selector)
                    if methodImplementation != nil {
                        typealias FuncType = @convention(c) (AnyObject, Selector, String, @escaping (Any?, Error?) -> Void) -> Void
                        let function = unsafeBitCast(methodImplementation, to: FuncType.self)
                        function(self.ko_webView, selector, script) { result, error in
                            if completion != nil {
                                completion!()
                            }
                        }
                        return true
                    }
                }
                return false
            }
        ]
        var stepIdx = 0
        while stepIdx < executionSteps.count {
            let step = executionSteps[stepIdx]
            let executed = step()
            if executed {
                break
            }
            stepIdx = stepIdx + 1
        }
    }
}

extension KoWebViewController {
    /// 设置系统通知监听
    fileprivate func ko_setupNotifications() {
        let notificationRegistrations: [() -> Void] = [
            {
                NotificationCenter.default.addObserver(self, selector: #selector(self.ko_notifyScreenshotTaken), name: UIApplication.userDidTakeScreenshotNotification, object: nil)
            },
            {
                NotificationCenter.default.addObserver(self, selector: #selector(self.ko_notifyScreenRecordingChanged), name: UIScreen.capturedDidChangeNotification, object: nil)
            },
            {
                NotificationCenter.default.addObserver(self, selector: #selector(self.ko_handleAppBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
            },
            {
                NotificationCenter.default.addObserver(self, selector: #selector(self.ko_handleAppEnterBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
            },
            {
                NotificationCenter.default.addObserver(self, selector: #selector(self.ko_handleKeyboardNotification(_:)), name: UIResponder.keyboardWillChangeFrameNotification, object: nil)
            },
            {
                NotificationCenter.default.addObserver(self, selector: #selector(self.ko_onBindInviteCode(_:)), name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil)
            }
        ]
        var registrationIndex = 0
        while registrationIndex < notificationRegistrations.count {
            let registration = notificationRegistrations[registrationIndex]
            registration()
            registrationIndex = registrationIndex + 1
        }
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        let dataExtractors: [(NSNotification) -> [String: Any]?] = [
            { notification in
                let userInfoData = notification.userInfo
                if userInfoData != nil {
                    let infoDict = userInfoData as? Dictionary<String, Any>
                    return infoDict
                }
                return nil
            }
        ]
        var extractorIdx = 0
        while extractorIdx < dataExtractors.count {
            let extractor = dataExtractors[extractorIdx]
            let extractedInfo = extractor(n)
            if extractedInfo != nil {
                ko_handleBind(extractedInfo!)
            }
            extractorIdx = extractorIdx + 1
        }
    }
    
    func ko_handleBind(_ info: [String: Any]) {
        let viewModelInstance = ko_viewModel
        let jsResult = viewModelInstance.ko_handleBind(info)
        let hasJS = jsResult != nil
        if hasJS {
            let jsString = jsResult!
            let movedToMain = ko_didMoveToMain
            if movedToMain {
                ko_evaluateJavaScript(jsString, completion: nil)
            } else {
                ko_jsWhenMoveToMain = jsString
            }
        }
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        let app = UIApplication.shared
        let timerDisabled = true
        app.isIdleTimerDisabled = timerDisabled
        let viewModel = ko_viewModel
        let stateValue = "resumed"
        let jsScript = viewModel.ko_buildAppLifecycleScript(state: stateValue)
        let completion: (() -> Void)? = nil
        ko_evaluateJavaScript(jsScript, completion: completion)
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        let viewModel = ko_viewModel
        let stateValue = "paused"
        let jsScript = viewModel.ko_buildAppLifecycleScript(state: stateValue)
        let completion: (() -> Void)? = nil
        ko_evaluateJavaScript(jsScript, completion: completion)
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        let viewModel = ko_viewModel
        let jsScript = viewModel.ko_buildScreenshotScript()
        let completion: (() -> Void)? = nil
        ko_evaluateJavaScript(jsScript, completion: completion)
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        let mainScreen = UIScreen.main
        let capturedFlag = mainScreen.isCaptured
        let isRecording = capturedFlag
        let viewModel = ko_viewModel
        let jsScript = viewModel.ko_buildScreenRecordingScript(isRecording: isRecording)
        let completion: (() -> Void)? = nil
        ko_evaluateJavaScript(jsScript, completion: completion)
    }
    
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        let notificationObj = notification
        let userInfoDict = notificationObj.userInfo
        if userInfoDict == nil {
            return
        }
        let userInfo = userInfoDict!
        let frameKey = UIResponder.keyboardFrameEndUserInfoKey
        let endFrameValue = userInfo[frameKey] as? CGRect
        if endFrameValue == nil {
            return
        }
        let endFrame = endFrameValue!
        let app = UIApplication.shared
        let windowsList = app.windows
        let firstWindow = windowsList.first
        if firstWindow == nil {
            return
        }
        let window = firstWindow!
        let durationKey = UIResponder.keyboardAnimationDurationUserInfoKey
        let durationValue = userInfo[durationKey] as? Double
        if durationValue == nil {
            return
        }
        let duration = durationValue!
        let windowHeight = window.frame.height
        let frameOriginY = endFrame.origin.y
        let height = windowHeight - frameOriginY
        let webViewObj = ko_webView
        if webViewObj == nil {
            return
        }
        let webView = webViewObj!
        let scrollView = webView.scrollView
        let zeroOffset = CGPoint.zero
        let animatedFlag = false
        scrollView.setContentOffset(zeroOffset, animated: animatedFlag)
        let isKeyboardHidden = height == 0
        let delayValue: Double = isKeyboardHidden ? 0.1 : 0
        let delayTime = DispatchTime.now() + delayValue
        let mainQueue = DispatchQueue.main
        mainQueue.asyncAfter(deadline: delayTime) { [weak self] in
            guard let self = self else { return }
            let viewModel = self.ko_viewModel
            let finalDuration = isKeyboardHidden ? 0 : duration
            let jsScript = viewModel.ko_buildKeyboardInsetScript(height: height, duration: finalDuration)
            let completion: (() -> Void)? = nil
            self.ko_evaluateJavaScript(jsScript, completion: completion)
        }
    }
}

extension KoWebViewController: WKNavigationDelegate, WKUIDelegate {
    
    public func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ko_progressView?.ko_setProgress(progress: 0.95)
        ko_viewModel.ko_didFinishLoad = true
        ko_viewModel.ko_deliverAfConversionIfNeeded()
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    @available(iOS 15.0, *) public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }
    
    public func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
            let web = KoWebViewController()
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: web)
            appDelegate.window?.makeKeyAndVisible()
        }
    }
}

extension KoWebViewController {
    
    /// 导航到简单WebView页面
    func ko_navigateToSimpleWeb(data: [String: String]) {
        let sharedApp = UIApplication.shared
        let appDelegateObj = sharedApp.delegate
        if appDelegateObj == nil {
            return
        }
        let appDelegate = appDelegateObj as? AppDelegate
        if appDelegate == nil {
            return
        }
        let windowObj = appDelegate!.window
        if windowObj == nil {
            return
        }
        let rootViewController = windowObj!.rootViewController
        if rootViewController == nil {
            return
        }
        let navigationController = rootViewController as? UINavigationController
        if navigationController == nil {
            return
        }
        let viewController = KoSimpleWebViewController()
        let urlString = data["url"]
        if urlString != nil {
            let urlValue = URL(string: urlString!)
            viewController.ko_url = urlValue
        } else {
            viewController.ko_url = nil
        }
        let showValue = data["show"]
        let prefersHidden = showValue != "1"
        viewController.ko_prefersNavigationBarHidden = prefersHidden
        let titleValue = data["title"]
        if titleValue != nil {
            viewController.title = titleValue
        } else {
            viewController.title = ""
        }
        navigationController!.pushViewController(viewController, animated: true)
    }
    
    /// 打开应用设置页面
    func ko_presentAppSettings() {
        var urlCreated = false
        var targetURL: URL? = nil
        let urlStringSource = UIApplication.openSettingsURLString
        let tempURL = URL(string: urlStringSource)
        if tempURL != nil {
            targetURL = tempURL
            urlCreated = true
        }
        if urlCreated {
            let appInstance = UIApplication.shared
            appInstance.open(targetURL!)
        }
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        if #available(iOS 14.0, *) {
            let sharedApp = UIApplication.shared
            let connectedScenes = sharedApp.connectedScenes
            let firstScene = connectedScenes.first
            if firstScene != nil {
                let windowScene = firstScene as? UIWindowScene
                if windowScene != nil {
                    SKStoreReviewController.requestReview(in: windowScene!)
                }
            }
        } else {
            let appInstance = KoApp.default
            let appIdValue = appInstance.ko_appId
            let urlTemplate = "https://apps.apple.com/app/id%@?action=write-review"
            let urlString = String(format: urlTemplate, appIdValue)
            let reviewURL = URL(string: urlString)
            if reviewURL != nil {
                let sharedApp = UIApplication.shared
                let emptyOptions: [UIApplication.OpenExternalURLOptionsKey: Any] = [:]
                sharedApp.open(reviewURL!, options: emptyOptions, completionHandler: nil)
            }
        }
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        let container = KoDependencyContainer.default
        let userRepo = container.ko_userRepository
        userRepo.ko_clearUser()
        let webViewInstance = ko_webView
        if webViewInstance != nil {
            webViewInstance!.navigationDelegate = nil
            webViewInstance!.uiDelegate = nil
        }
        let sharedApp = UIApplication.shared
        let appDelegateObj = sharedApp.delegate
        if appDelegateObj != nil {
            let appDelegate = appDelegateObj as? AppDelegate
            if appDelegate != nil {
                appDelegate!.changeRootViewController()
            }
        }
    }
}

extension KoWebViewController {
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {  
        let messageName = name
        let messageBody = body
        switch messageName {
        case "EnableEdgePan":
            let bodyDict = messageBody as? [String: Any]
            if bodyDict == nil {
                return
            }
            let enableValue = bodyDict!["enable"] as? String
            let leftEdgeValue = bodyDict!["left"] as? String
            if enableValue == nil || leftEdgeValue == nil {
                return
            }
            let enableFlag = enableValue! == "1"
            let leftType = leftEdgeValue! == "1"
            ko_updateEdgePanGesture(enable: enableFlag, type: leftType)
            if enableFlag {
                let jsScript = "HttpTool.NativeToJs('recharge')"
                self.ko_evaluateJavaScript(jsScript, completion: nil)
            }
        case "DidMoveToMainPage":
            let progressView = ko_progressView
            let fullProgress: CGFloat = 1
            progressView?.ko_setProgress(progress: fullProgress)
            let firstDelay: Double = 0.1
            let firstDelayTime = DispatchTime.now() + firstDelay
            let mainQueue = DispatchQueue.main
            mainQueue.asyncAfter(deadline: firstDelayTime) { [weak self] in
                guard let self = self else { return }
                let launchView = self.ko_launchView
                if launchView == nil {
                    return
                }
                let launch = launchView!
                let parentView = launch.superview
                if parentView == nil {
                    return
                }
                let webViewObj = self.ko_webView
                if webViewObj == nil {
                    return
                }
                let webView = webViewObj!
                let transitionDuration: TimeInterval = 0.1
                let transitionOptions: UIView.AnimationOptions = [.transitionCrossDissolve, .curveEaseInOut]
                UIView.transition(from: launch, to: webView, duration: transitionDuration, options: transitionOptions) { _ in
                    self.ko_launchView?.removeFromSuperview()
                    self.ko_progressView?.removeFromSuperview()
                    self.ko_launchView = nil
                    self.ko_progressView = nil
                }
            }
            ko_didMoveToMain = true
            let secondDelay: Double = 0.2
            let secondDelayTime = DispatchTime.now() + secondDelay
            mainQueue.asyncAfter(deadline: secondDelayTime) { [weak self] in
                if self == nil {
                    return
                }
                let pendingJS = self?.ko_jsWhenMoveToMain
                if pendingJS != nil {
                    let jsString = pendingJS!
                    self?.ko_jsWhenMoveToMain = nil
                    let completion: (() -> Void)? = nil
                    self?.ko_evaluateJavaScript(jsString, completion: completion)
                }
            }
        case "newTppClose":
            let jsScript1 = "newTppClose();"
            let completion1: (() -> Void)? = nil
            ko_evaluateJavaScript(jsScript1, completion: completion1)
        case "openVipService":
            let jsScript2 = "openVipService();"
            let completion2: (() -> Void)? = nil
            ko_evaluateJavaScript(jsScript2, completion: completion2)
        case "recharge":
            let jsScript3 = "recharge();"
            let completion3: (() -> Void)? = nil
            ko_evaluateJavaScript(jsScript3, completion: completion3)
        case "Logout":
            ko_switchToLoginScreen()
        case "OpenAppBrowser":
            let urlString = messageBody as? String
            if urlString != nil {
                let urlValue = URL(string: urlString!)
                if urlValue != nil {
                    let url = urlValue!
                    let safariVC = SFSafariViewController(url: url)
                    let animated = true
                    present(safariVC, animated: animated)
                }
            }
        case "OpenLink":
            let linkString = messageBody as? String
            if linkString != nil {
                let linkURL = URL(string: linkString!)
                if linkURL != nil {
                    let url = linkURL!
                    let app = UIApplication.shared
                    let emptyOptions: [UIApplication.OpenExternalURLOptionsKey: Any] = [:]
                    let completionHandler: ((Bool) -> Void)? = nil
                    app.open(url, options: emptyOptions, completionHandler: completionHandler)
                }
            }
        case "LogPurchase":
            let purchaseDict = messageBody as? [String: Any]
            if purchaseDict == nil {
                return
            }
            let dictionary = purchaseDict!
            let viewModel = ko_viewModel
            viewModel.ko_logPurchase(data: dictionary)
        case "OpenAppStoreReview":
            ko_presentAppStoreReview()
        case "OpenAppSettings":
            ko_presentAppSettings()
        case "OpenInternalWeb":
            let webDict = messageBody as? [String: String]
            if webDict != nil {
                let dictionary = webDict!
                ko_navigateToSimpleWeb(data: dictionary)
            }
        case "UpdateLanguage":
            let langCode = messageBody as? String
            if langCode != nil {
                let lang = langCode!
                let container = ko_container
                let languageService = container.ko_languageService
                languageService.ko_setLanguageCode(lang)
            }
        case "CallNativeAction":
            let jsonString = messageBody as? String
            if jsonString == nil {
                break
            }
            let jsonStr = jsonString!
            let encoding = String.Encoding.utf8
            let jsonData = jsonStr.data(using: encoding)
            if jsonData == nil {
                break
            }
            let data = jsonData!
            let jsonObject = try? JSONSerialization.jsonObject(with: data)
            let dict = jsonObject as? [String: Any]
            if dict == nil {
                break
            }
            let actionValue = dict!["action"] as? String
            let paramValue = dict!["param"] as? [String: Any]
            if actionValue == nil || paramValue == nil {
                break
            }
            let action = actionValue!
            let param = paramValue!
            ko_handleWebAction(action, param)
        case "OpenAppPurchase":
            let purchaseData = messageBody as? [String: Any]
            if purchaseData != nil {
                let dictionary = purchaseData!
                ko_openInAppPurchase(data: dictionary)
            }
        default:
            break
        }
    }
}

extension KoWebViewController: WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        DispatchQueue.main.async {
            self.ko_handleScriptMessage(message.name, message.body)
        }
    }
}

extension KoWebViewController {
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
        let actionName = action
        let parameters = param
        let actionIdValue = parameters["actionId"] as? String
        if actionIdValue == nil {
            return
        }
        let actionId = actionIdValue!
        switch actionName {
        case "saveImage":
            let widthValue = parameters["width"] as? CGFloat
            let qrUrlValue = parameters["qrUrl"] as? String
            let textValue = parameters["text"] as? String
            var hasAllParams = false
            if widthValue != nil && qrUrlValue != nil && textValue != nil {
                hasAllParams = true
            }
            if hasAllParams {
                let width = widthValue!
                let qrUrl = qrUrlValue!
                let text = textValue!
                ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
            }
            
        case "shareToNotes":
            let textValue = parameters["text"] as? String
            if textValue != nil {
                let text = textValue!
                ko_shareToNotes(text: text, actionId: actionId)
            }
        case "sendLocalNotification":
            let titleValue = parameters["title"] as? String
            let contentValue = parameters["content"] as? String
            let payloadValue = parameters["payload"] as? String
            var allValid = false
            if titleValue != nil && contentValue != nil && payloadValue != nil {
                allValid = true
            }
            if allValid {
                let title = titleValue!
                let content = contentValue!
                let payload = payloadValue!
                ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
            } else {
                let errorKey = "error"
                let errorMsg = "Invalid parameters"
                var errorData: [String: Any] = [:]
                errorData[errorKey] = errorMsg
                let failureCode = 0
                ko_callNativeActionResult(action: actionName, code: failureCode, actionId: actionId, extraData: errorData)
                return
            }
        case "silenceLogin":
            ko_handleSilenceLogin(actionName, parameters)
        case "toCLogout":
            let defaults = UserDefaults.standard
            let toCKey = "toC"
            let toCValue = true
            defaults.set(toCValue, forKey: toCKey)
            let container = KoDependencyContainer.default
            let userRepo = container.ko_userRepository
            userRepo.ko_clearUser()
        case "isTestFlightInstalled":
            var installed = false
            let testFlightURL = "itms-beta://"
            let urlObj = URL(string: testFlightURL)
            if urlObj != nil {
                let url = urlObj!
                let app = UIApplication.shared
                let canOpen = app.canOpenURL(url)
                installed = canOpen
            }
            let resultCode = installed ? 1 : 0
            let extraData: [String: Any]? = nil
            ko_callNativeActionResult(action: actionName, code: resultCode, actionId: actionId, extraData: extraData)
        case "onPurchase":
            let successCode = 1
            let emptyExtra: [String: Any]? = nil
            ko_callNativeActionResult(action: actionName, code: successCode, actionId: actionId, extraData: emptyExtra)
        case "onCreateOrder":
            let container = ko_container
            let analyticsService = container.ko_analyticsService
            analyticsService.ko_ajCreateOrderEvent()
            let successCode = 1
            let emptyExtra: [String: Any]? = nil
            ko_callNativeActionResult(action: actionName, code: successCode, actionId: actionId, extraData: emptyExtra)
        default:
            break
        }
    }
    
    private func ko_showLoginMessage(_ message: String?) {
        let messageText = message
        var shouldShow = false
        var displayMessage = ""
        if messageText != nil {
            let msgValue = messageText!
            let notEmpty = !msgValue.isEmpty
            if notEmpty {
                shouldShow = true
                displayMessage = msgValue
            }
        }
        if shouldShow {
            let alertTitle: String? = nil
            let alertStyle = UIAlertController.Style.alert
            let alertController = UIAlertController(title: alertTitle, message: displayMessage, preferredStyle: alertStyle)
            let okTitle = "OK".ko_localized
            let okStyle = UIAlertAction.Style.default
            let okAction = UIAlertAction(title: okTitle, style: okStyle)
            alertController.addAction(okAction)
            let animated = true
            present(alertController, animated: animated)
        }
    }
    
    /// 启动应用内购买流程
    private func ko_openInAppPurchase(data: [String: Any]) {
        let purchaseData = data
        let goodsCodeValue = purchaseData["goodsCode"] as? String
        if goodsCodeValue == nil {
            return
        }
        let goodsCode = goodsCodeValue!
        let container = ko_container
        let orderRepo = container.ko_orderRepository
        orderRepo.ko_addLog = { [weak self] json in
            guard let self = self else { return }
            let viewModel = self.ko_viewModel
            let jsScript = viewModel.ko_buildIapLogScript(json: json)
            let mainQueue = DispatchQueue.main
            mainQueue.async {
                self.ko_evaluateJavaScript(jsScript, completion: nil)
            }
        }
        var param: [String: String] = [:]
        let goodsCodeKey = "goodsCode"
        param[goodsCodeKey] = goodsCode
        let payChannelKey = "payChannel"
        param[payChannelKey] = "IAP"
        let entryKey = "entry"
        let paySourceValue = purchaseData["paySource"] as? String ?? ""
        param[entryKey] = paySourceValue
        let sourceKey = "source"
        let invitationValue = purchaseData["invitationId"] as? String ?? ""
        param[sourceKey] = invitationValue
        SVProgressHUD.show()
        let iapService = container.ko_iapService
        iapService.ko_startPurchase(data: param) { [weak self] status, data in
            guard let self = self else {
                return
            }
            let statusValue = status
            let resultData = data
            switch statusValue {
            case "success":
                SVProgressHUD.dismiss()
                let orderDict = resultData as? [String: Any]
                if orderDict != nil {
                    let actionName = "iapSuccess"
                    let codeValue = 1
                    let actionIdValue = "0"
                    self.ko_callNativeActionResult(action: actionName, code: codeValue, actionId: actionIdValue, extraData: orderDict)
                }
            case "failed":
                let messageString = resultData as? String
                if messageString != nil {
                    SVProgressHUD.showInfo(withStatus: messageString!)
                } else {
                    let localizedText = "Purchase failed".ko_localized
                    SVProgressHUD.showInfo(withStatus: localizedText)
                }
            default:
                SVProgressHUD.dismiss()
            }
        }
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        let responseData = data
        let actionName = action
        let parameters = param
        let viewModel = ko_viewModel
        let result = viewModel.ko_handleLoginResponse(data: responseData)
        let isSuccess = result.success
        if isSuccess {
            let jsScriptValue = result.jsScript
            let hasScript = jsScriptValue != nil
            if hasScript {
                let jsString = jsScriptValue!
                ko_evaluateJavaScript(jsString, completion: nil)
            }
            let userDefaults = UserDefaults.standard
            let toCKey = "toC"
            userDefaults.removeObject(forKey: toCKey)
            let delayTime = DispatchTime.now() + 1
            let mainQueue = DispatchQueue.main
            mainQueue.asyncAfter(deadline: delayTime) { [weak self] in
                guard let self = self else { return }
                let actionIdValue = parameters["actionId"] as? String ?? ""
                let successCode = 1
                self.ko_callNativeActionResult(action: actionName, code: successCode, actionId: actionIdValue)
            }
        } else {
            viewModel.ko_isNetworkAvailable { [weak self] available in
                guard let self = self else { return }
                let networkAvailable = available
                if networkAvailable {
                    let messageValue = result.message
                    var shouldShowMessage = false
                    var messageToShow = ""
                    if messageValue != nil {
                        let msgContent = messageValue!
                        let notEmpty = !msgContent.isEmpty
                        if notEmpty {
                            shouldShowMessage = true
                            messageToShow = msgContent
                        }
                    }
                    if shouldShowMessage {
                        self.ko_showLoginMessage(messageToShow)
                    } else {
                        let noInternetText = "No Internet Connection".ko_localized
                        self.ko_showLoginMessage(noInternetText)
                    }
                } else {
                    self.ko_showNetworkAlert()
                }
                let mainQueue = DispatchQueue.main
                mainQueue.async {
                    let actionIdValue = parameters["actionId"] as? String ?? ""
                    let failureCode = 0
                    self.ko_callNativeActionResult(action: actionName, code: failureCode, actionId: actionIdValue)
                }
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        let alertTitleText = "No Network Connection".ko_localized
        let alertMessageText = "No network connection. Please check your internet settings.".ko_localized
        let alertPreferredStyle = UIAlertController.Style.alert
        let alertController = UIAlertController(title: alertTitleText, message: alertMessageText, preferredStyle: alertPreferredStyle)
        let cancelTitle = "Cancel".ko_localized
        let cancelStyle = UIAlertAction.Style.cancel
        let cancelAction = UIAlertAction(title: cancelTitle, style: cancelStyle)
        alertController.addAction(cancelAction)
        let settingsTitle = "Open Settings".ko_localized
        let settingsStyle = UIAlertAction.Style.default
        let settingsAction = UIAlertAction(title: settingsTitle, style: settingsStyle) { _ in
            let urlString = UIApplication.openSettingsURLString
            let settingsURL = URL(string: urlString)
            if settingsURL != nil {
                let app = UIApplication.shared
                app.open(settingsURL!)
            }
        }
        alertController.addAction(settingsAction)
        let animatedFlag = true
        present(alertController, animated: animatedFlag)
    }
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        let container = KoDependencyContainer.default
        let authService = container.ko_authService
        let inviteCodeValue: String? = nil
        authService.ko_manualLogin(inviteCode: inviteCodeValue) { [weak self] data in
            guard let self = self else { return }
            let actionValue = action
            let paramValue = param
            self.ko_handleLoginResp(data, action: actionValue, param: paramValue)
        }
    }
    
    // 通知发送
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        let viewModelInstance = ko_viewModel
        let titleValue = title
        let contentValue = content
        let payloadValue = payload
        viewModelInstance.ko_sendLocalNotification(title: titleValue, content: contentValue, payload: payloadValue) { [weak self] success, error in
            guard let self = self else { return }
            var extraData: [String: Any]? = nil
            let errorObj = error
            if errorObj != nil {
                let errorKey = "error"
                var errorDict: [String: Any] = [:]
                errorDict[errorKey] = errorObj!
                extraData = errorDict
            }
            let actionName = "sendLocalNotification"
            let resultCode = success ? 1 : 0
            let actionIdValue = actionId
            self.ko_callNativeActionResult(action: actionName, code: resultCode, actionId: actionIdValue, extraData: extraData)
        }
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        var resultViewController: UIViewController? = nil
        var modernIOSAvailable = false
        if #available(iOS 13.0, *) {
            modernIOSAvailable = true
        }
        if modernIOSAvailable {
            let rootVC = ko_findModernKeyWindowRoot()
            if rootVC != nil {
                resultViewController = rootVC
            }
        }
        if resultViewController == nil {
            let legacyRoot = ko_findLegacyKeyWindowRoot()
            resultViewController = legacyRoot
        }
        return resultViewController
    }
    
    /// Find root VC using modern API
    private func ko_findModernKeyWindowRoot() -> UIViewController? {
        if #available(iOS 13.0, *) {
            let app = UIApplication.shared
            let allScenes = app.connectedScenes
            var index = 0
            let sceneArray = Array(allScenes)
            while index < sceneArray.count {
                let scene = sceneArray[index]
                if scene is UIWindowScene {
                    let windowScene = scene as! UIWindowScene
                    let windows = windowScene.windows
                    var windowIdx = 0
                    while windowIdx < windows.count {
                        let window = windows[windowIdx]
                        if window.isKeyWindow {
                            return window.rootViewController
                        }
                        windowIdx = windowIdx + 1
                    }
                }
                index = index + 1
            }
        }
        return nil
    }
    
    /// Find root VC using legacy API
    private func ko_findLegacyKeyWindowRoot() -> UIViewController? {
        var resultVC: UIViewController? = nil
        let appInstance = UIApplication.shared
        let windowInstance = appInstance.keyWindow
        let hasWindow = windowInstance != nil
        if hasWindow {
            let rootVC = windowInstance!.rootViewController
            resultVC = rootVC
        }
        return resultVC
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        let mainQueue = DispatchQueue.main
        mainQueue.async { [weak self] in
            guard let self = self else { return }
            let activityItems: [Any] = [text]
            let activityController = UIActivityViewController(activityItems: activityItems, applicationActivities: nil)
            let completionHandler: UIActivityViewController.CompletionWithItemsHandler = { activityType, completed, items, error in
                let resultCode = self.ko_calculateShareResultCode(activityType: activityType, completed: completed, error: error)
                let extraData = self.ko_buildShareExtraData(error: error)
                self.ko_callNativeActionResult(action: "shareToNotes", code: resultCode, actionId: actionId, extraData: extraData)
            }
            activityController.completionWithItemsHandler = completionHandler
            let topViewController = self.ko_getKeyWindowRootViewController()
            if topViewController != nil {
                topViewController!.present(activityController, animated: true, completion: nil)
            }
        }
    }
    
    /// Calculate share result code
    private func ko_calculateShareResultCode(activityType: UIActivity.ActivityType?, completed: Bool, error: Error?) -> Int {
        var resultCode = 0
        let isCompleted = completed
        if isCompleted {
            let typeValue = activityType
            let hasType = typeValue != nil
            if hasType {
                let typeRawString = typeValue!.rawValue
                let expectedExtension = "com.apple.mobilenotes.SharingExtension"
                let isNotesExtension = typeRawString == expectedExtension
                if isNotesExtension {
                    resultCode = 1
                }
            }
        }
        return resultCode
    }
    
    /// Build share extra data
    private func ko_buildShareExtraData(error: Error?) -> [String: Any]? {
        var resultDict: [String: Any]? = nil
        let errorObj = error
        let hasError = errorObj != nil
        if hasError {
            let descString = errorObj!.localizedDescription
            let errorKey = "error"
            var tempDict: [String: Any] = [:]
            tempDict[errorKey] = descString
            resultDict = tempDict
        }
        return resultDict
    }
    
    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        let viewModelInstance = ko_viewModel
        let actionValue = action
        let codeValue = code
        let actionIdValue = actionId
        let extraDataValue = extraData
        let jsResult = viewModelInstance.ko_buildNativeActionResult(action: actionValue, code: codeValue, actionId: actionIdValue, extraData: extraDataValue)
        let hasJS = jsResult != nil
        if hasJS {
            let jsString = jsResult!
            let mainQueue = DispatchQueue.main
            mainQueue.async { [weak self] in
                self?.ko_evaluateJavaScript(jsString, completion: nil)
            }
        }
    }
    
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        let viewModelInstance = ko_viewModel
        let widthValue = width
        let urlValue = qrUrl
        let textValue = text
        viewModelInstance.ko_generateAndSaveQRCodeImage(width: widthValue, qrUrl: urlValue, text: textValue) { [weak self] success, error in
            guard let self = self else { return }
            var extraData: [String: Any]? = nil
            let errorObj = error
            if errorObj != nil {
                let errorKey = "error"
                var errorDict: [String: Any] = [:]
                errorDict[errorKey] = errorObj!
                extraData = errorDict
            }
            let actionName = "saveImage"
            let resultCode = success ? 1 : 0
            let actionIdValue = actionId
            self.ko_callNativeActionResult(action: actionName, code: resultCode, actionId: actionIdValue, extraData: extraData)
        }
    }
}

extension KoWebViewController: UNUserNotificationCenterDelegate {

    func userNotificationCenter(_ center: UNUserNotificationCenter,
                                didReceive response: UNNotificationResponse,
                                withCompletionHandler completionHandler: @escaping () -> Void) {
        let userInfo = response.notification.request.content.userInfo as? [String: Any]
        ko_callNativeActionResult(
            action: "clickLocalNotification",
            code: 1,
            actionId: "0",
            extraData: userInfo
        )
        completionHandler()
    }
}
