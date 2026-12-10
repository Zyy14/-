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
import CoreImage.CIFilterBuiltins
import Photos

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


class KoWebViewViewModel {
    var ko_afConversionCheck = false
    var ko_didFinishLoad = false
    var ko_isRestoringOffset = false
    var ko_onEvaluateJS: ((String) -> Void)?
    
    /// Refactored with B3+D2: Callback registration with inverted dependency
    init() {
        ko_registerSimpleWebCallback()
    }
    
    /// Register callback for simple web visibility changes
    fileprivate func ko_registerSimpleWebCallback() {
        let appInstance = KoApp.default
        
        appInstance.ko_onSimpleWebShow = { [weak self] visibilityFlag in
            guard let self = self else { return }
            
            let jsCommand = self.ko_buildWebShowScript(visible: visibilityFlag)
            
            if let evaluationHandler = self.ko_onEvaluateJS {
                evaluationHandler(jsCommand)
            }
        }
    }
    
    /// Build JavaScript command for web show event
    fileprivate func ko_buildWebShowScript(visible: Bool) -> String {
        var scriptParts: [String] = []
        scriptParts.append("innerWebShow('")
        let visibilityValue = visible ? "1" : "0"
        scriptParts.append(visibilityValue)
        scriptParts.append("');")
        let fullScript = scriptParts.joined()
        return fullScript
    }
    
    /// Refactored with A1+D2: Guard-based early exit with callback injection
    func ko_prepareConversion() {
        let appInstance = KoApp.default
        let conversionDataExists = (appInstance.ko_afConversion != nil)
        
        guard !conversionDataExists else {
            return
        }
        
        ko_installConversionCallback()
    }
    
    /// Install conversion data ready callback
    fileprivate func ko_installConversionCallback() {
        let appInstance = KoApp.default
        
        appInstance.ko_onAfConversion = { [weak self] in
            guard let self = self else { return }
            
            let checkFlag = true
            self.ko_afConversionCheck = checkFlag
            
            self.ko_deliverAfConversionIfNeeded()
        }
    }
    
    /// Refactored with B3+A3: Phase-based delivery with state validation
    func ko_deliverAfConversionIfNeeded() {
        let canDeliver = ko_validateDeliveryConditions()
        guard canDeliver else {
            return
        }
        
        ko_resetConversionState()
        
        let scriptContent = ko_prepareConversionScript()
        guard let jsCommand = scriptContent else {
            return
        }
        
        ko_scheduleConversionDelivery(script: jsCommand)
    }
    
    /// Validate conditions for conversion delivery
    fileprivate func ko_validateDeliveryConditions() -> Bool {
        let checkFlagSet = ko_afConversionCheck
        let loadCompleted = ko_didFinishLoad
        
        let bothConditionsMet = (checkFlagSet && loadCompleted)
        return bothConditionsMet
    }
    
    /// Reset conversion delivery state
    fileprivate func ko_resetConversionState() {
        ko_afConversionCheck = false
        
        let appInstance = KoApp.default
        appInstance.ko_onAfConversion = nil
    }
    
    /// Prepare conversion script from data
    fileprivate func ko_prepareConversionScript() -> String? {
        let appInstance = KoApp.default
        
        guard let conversionDict = appInstance.ko_afConversion else {
            return nil
        }
        
        guard let jsonData = try? JSONSerialization.data(withJSONObject: conversionDict, options: []) else {
            return nil
        }
        
        let encodingType = String.Encoding.utf8
        guard let jsonText = String(data: jsonData, encoding: encodingType) else {
            return nil
        }
        
        var scriptBuilder: [String] = []
        scriptBuilder.append("afConversion('")
        scriptBuilder.append(jsonText)
        scriptBuilder.append("');")
        
        let finalScript = scriptBuilder.joined()
        return finalScript
    }
    
    /// Schedule delayed conversion delivery
    fileprivate func ko_scheduleConversionDelivery(script: String) {
        let delaySeconds = 5.0 as Double
        let deliveryTime = DispatchTime.now() + delaySeconds
        
        DispatchQueue.main.asyncAfter(deadline: deliveryTime) { [weak self] in
            guard let self = self else { return }
            
            if let handler = self.ko_onEvaluateJS {
                handler(script)
            }
        }
    }
    
    /// Refactored with B3+C1: Builder pattern with phase assembly
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let controller = WKUserContentController()
        
        ko_attachUserScripts(controller: controller)
        ko_registerMessageHandlers(controller: controller, delegate: delegate)
        
        return controller
    }
    
    /// Attach user scripts to controller
    fileprivate func ko_attachUserScripts(controller: WKUserContentController) {
        let configurationScript = ko_createConfigScript()
        controller.addUserScript(configurationScript)
        
        let safeAreaScript = ko_createSafeAreaScript()
        controller.addUserScript(safeAreaScript)
        
        let logoScriptOptional = ko_createLogoScript()
        if let logoScript = logoScriptOptional {
            controller.addUserScript(logoScript)
        }
    }
    
    /// Register message handlers to controller
    fileprivate func ko_registerMessageHandlers(controller: WKUserContentController, delegate: WKScriptMessageHandler) {
        let handlerNames = ko_messageHandlers
        
        handlerNames.forEach { handlerName in
            let weakHandler = KoWeakScriptMessageHandler(delegate: delegate)
            controller.add(weakHandler, name: handlerName)
        }
    }
    
    /// Refactored with B1+E1: Functional transformation with declarative construction
    fileprivate func ko_createConfigScript() -> WKUserScript {
        let configJSON = ko_loginConfigJson()
        let scriptSource = ko_wrapConfigInWindowAssignment(json: configJSON)
        
        let injectionTiming = WKUserScriptInjectionTime.atDocumentStart
        let mainFrameOnly = false
        
        let scriptObject = WKUserScript(source: scriptSource, injectionTime: injectionTiming, forMainFrameOnly: mainFrameOnly)
        
        return scriptObject
    }
    
    /// Wrap configuration JSON in window assignment
    fileprivate func ko_wrapConfigInWindowAssignment(json: String) -> String {
        let formatTemplate = "window.appConfigOptions = %@;"
        let formattedScript = String(format: formatTemplate, json)
        
        return formattedScript
    }
    
    /// Refactored with B1+E2: Compositional building with edge-based iteration
    fileprivate func ko_createSafeAreaScript() -> WKUserScript {
        let insetValues = ko_extractSafeAreaInsets()
        let scriptSource = ko_assembleSafeAreaScript(insets: insetValues)
        
        let injectionTiming = WKUserScriptInjectionTime.atDocumentStart
        let mainFrameOnly = false
        
        let scriptObject = WKUserScript(source: scriptSource, injectionTime: injectionTiming, forMainFrameOnly: mainFrameOnly)
        
        return scriptObject
    }
    
    /// Extract safe area inset values
    fileprivate func ko_extractSafeAreaInsets() -> [String: Double] {
        let appInstance = UIApplication.shared
        let firstWindow = appInstance.windows.first
        let insets = firstWindow?.safeAreaInsets
        
        var insetMap: [String: Double] = [:]
        insetMap["top"] = Double(insets?.top ?? 0)
        insetMap["bottom"] = Double(insets?.bottom ?? 0)
        insetMap["left"] = Double(insets?.left ?? 0)
        insetMap["right"] = Double(insets?.right ?? 0)
        
        return insetMap
    }
    
    /// Assemble safe area script from inset values
    fileprivate func ko_assembleSafeAreaScript(insets: [String: Double]) -> String {
        var scriptParts: [String] = []
        scriptParts.append("window.safeAreaInsets = { ")
        
        let edgeKeys = ["top", "bottom", "left", "right"]
        
        for (index, edgeKey) in edgeKeys.enumerated() {
            let insetValue = insets[edgeKey] ?? 0
            let formattedValue = String(format: "%.0f", insetValue)
            
            let separator = (index < edgeKeys.count - 1) ? ", " : " "
            let edgePart = String(format: "%@: %@%@", edgeKey, formattedValue, separator)
            
            scriptParts.append(edgePart)
        }
        
        scriptParts.append("};")
        
        let fullScript = scriptParts.joined()
        return fullScript
    }
    
    /// Refactored with A1+B1: Guard chain with data transformation pipeline
    fileprivate func ko_createLogoScript() -> WKUserScript? {
        let logoImageOptional = ko_loadLogoImage()
        guard let logoImage = logoImageOptional else {
            return nil
        }
        
        let compressedDataOptional = ko_compressImageToJPEG(image: logoImage)
        guard let compressedData = compressedDataOptional else {
            return nil
        }
        
        let dataURI = ko_convertToBase64DataURI(data: compressedData)
        let scriptSource = ko_wrapDataURIInScript(uri: dataURI)
        
        let injectionTiming = WKUserScriptInjectionTime.atDocumentStart
        let mainFrameOnly = false
        
        let scriptObject = WKUserScript(source: scriptSource, injectionTime: injectionTiming, forMainFrameOnly: mainFrameOnly)
        
        return scriptObject
    }
    
    /// Load logo image from bundle
    fileprivate func ko_loadLogoImage() -> UIImage? {
        let appInstance = KoApp.default
        let logoName = appInstance.ko_roundLogoName
        
        let image = UIImage(named: logoName)
        return image
    }
    
    /// Compress image to JPEG format
    fileprivate func ko_compressImageToJPEG(image: UIImage) -> Data? {
        let compressionQuality = 0.2 as CGFloat
        let jpegData = image.jpegData(compressionQuality: compressionQuality)
        
        return jpegData
    }
    
    /// Convert data to Base64 data URI
    fileprivate func ko_convertToBase64DataURI(data: Data) -> String {
        let base64Encoded = data.base64EncodedString()
        
        let mimePrefix = "data:image/jpeg;base64,"
        let fullDataURI = mimePrefix + base64Encoded
        
        return fullDataURI
    }
    
    /// Wrap data URI in JavaScript assignment
    fileprivate func ko_wrapDataURIInScript(uri: String) -> String {
        let formatTemplate = "window.appIconBase64 = '%@';"
        let formattedScript = String(format: formatTemplate, uri)
        
        return formattedScript
    }
    
    /// Refactored with B2+E1: Configuration-driven collection building
    fileprivate var ko_messageHandlers: [String] {
        let handlerCollection = ko_buildMessageHandlerCollection()
        return handlerCollection
    }
    
    /// Build message handler name collection
    fileprivate func ko_buildMessageHandlerCollection() -> [String] {
        var handlerNames: [String] = []
        
        let authHandlers = ko_getAuthenticationHandlers()
        handlerNames.append(contentsOf: authHandlers)
        
        let navigationHandlers = ko_getNavigationHandlers()
        handlerNames.append(contentsOf: navigationHandlers)
        
        let analyticsHandlers = ko_getAnalyticsHandlers()
        handlerNames.append(contentsOf: analyticsHandlers)
        
        let featureHandlers = ko_getFeatureHandlers()
        handlerNames.append(contentsOf: featureHandlers)
        
        let pageHandlers = ko_getPageLifecycleHandlers()
        handlerNames.append(contentsOf: pageHandlers)
        
        let actionHandlers = ko_getActionHandlers()
        handlerNames.append(contentsOf: actionHandlers)
        
        return handlerNames
    }
    
    /// Get authentication-related handlers
    fileprivate func ko_getAuthenticationHandlers() -> [String] {
        var handlers: [String] = []
        handlers.append("Logout")
        return handlers
    }
    
    /// Get navigation-related handlers
    fileprivate func ko_getNavigationHandlers() -> [String] {
        var handlers: [String] = []
        handlers.append("OpenAppBrowser")
        handlers.append("OpenLink")
        handlers.append("OpenInternalWeb")
        return handlers
    }
    
    /// Get analytics-related handlers
    fileprivate func ko_getAnalyticsHandlers() -> [String] {
        var handlers: [String] = []
        handlers.append("LogPurchase")
        return handlers
    }
    
    /// Get feature-related handlers
    fileprivate func ko_getFeatureHandlers() -> [String] {
        var handlers: [String] = []
        handlers.append("OpenAppStoreReview")
        handlers.append("OpenAppSettings")
        handlers.append("UpdateCoins")
        handlers.append("UpdateLanguage")
        return handlers
    }
    
    /// Get page lifecycle handlers
    fileprivate func ko_getPageLifecycleHandlers() -> [String] {
        var handlers: [String] = []
        handlers.append("newTppClose")
        handlers.append("openVipService")
        handlers.append("recharge")
        handlers.append("DidMoveToMainPage")
        handlers.append("EnableEdgePan")
        return handlers
    }
    
    /// Get action handlers
    fileprivate func ko_getActionHandlers() -> [String] {
        var handlers: [String] = []
        handlers.append("CallNativeAction")
        return handlers
    }
    
    /// Refactored with B3+C1+D3: Multi-phase configuration assembly with modular builders
    func ko_loginConfigJson() -> String {
        let configurationData = ko_assembleLoginConfiguration()
        let jsonString = ko_serializeConfigurationToJSON(config: configurationData)
        
        return jsonString
    }
    
    /// Assemble complete login configuration
    fileprivate func ko_assembleLoginConfiguration() -> [String: Any] {
        var configuration: [String: Any] = [:]
        
        let httpHeaders = KoAPIClient.ko_baseHeaders()
        configuration["http_headers"] = httpHeaders
        
        let baseURLConfig = ko_buildBaseURLConfiguration()
        configuration["appBaseUrl"] = baseURLConfig
        
        let packageInfo = ko_buildPackageInformation()
        configuration["appPackageInfo"] = packageInfo
        
        ko_appendEncryptionAndStrategyData(to: &configuration)
        ko_appendUserAndAnalyticsData(to: &configuration)
        ko_appendFeatureFlagsAndCodes(to: &configuration)
        configuration["supportWhatsappTg"] = "1"
        return configuration
    }
    
    /// Build base URL configuration
    fileprivate func ko_buildBaseURLConfiguration() -> [String: String] {
        let appInstance = KoApp.default
        
        var urlConfig: [String: String] = [:]
        urlConfig["app"] = appInstance.ko_app
        urlConfig["im"] = appInstance.ko_im
        urlConfig["log"] = appInstance.ko_log
        urlConfig["privacyLink"] = appInstance.ko_privacy
        urlConfig["termsLink"] = appInstance.ko_terms
        
        return urlConfig
    }
    
    /// Build package information
    fileprivate func ko_buildPackageInformation() -> [String: String] {
        let currentLocale = Locale.current
        let languageCode = currentLocale.languageCode ?? "en"
        
        let appName = ko_extractApplicationName()
        
        let appInstance = KoApp.default
        let packageName = appInstance.ko_pkg
        
        var packageInfo: [String: String] = [:]
        packageInfo["lanId"] = languageCode
        packageInfo["appName"] = appName
        packageInfo["packageName"] = packageName
        
        return packageInfo
    }
    
    /// Extract application display name
    fileprivate func ko_extractApplicationName() -> String {
        let mainBundle = Bundle.main
        
        let displayNameKey = "CFBundleDisplayName"
        if let displayName = mainBundle.object(forInfoDictionaryKey: displayNameKey) as? String {
            return displayName
        }
        
        let bundleNameKey = "CFBundleName"
        if let bundleName = mainBundle.object(forInfoDictionaryKey: bundleNameKey) as? String {
            return bundleName
        }
        
        return ""
    }
    
    /// Append encryption and strategy data
    fileprivate func ko_appendEncryptionAndStrategyData(to configuration: inout [String: Any]) {
        let appInstance = KoApp.default
        
        let encryptionData = appInstance.ko_encConfig ?? [:]
        configuration["encConfigData"] = encryptionData
        
        let strategyData = appInstance.ko_strategy ?? [:]
        configuration["strategyData"] = strategyData
    }
    
    /// Append user and analytics data
    fileprivate func ko_appendUserAndAnalyticsData(to configuration: inout [String: Any]) {
        let appInstance = KoApp.default
        
        let userData = appInstance.ko_user ?? [:]
        configuration["userInfo"] = userData
        
        let isNewUser = appInstance.ko_isNewUser
        let newUserFlag = isNewUser ? "1" : "0"
        configuration["isNewUser"] = newUserFlag
        
        let appIdentifier = appInstance.ko_appId
        configuration["appId"] = appIdentifier
        
        let afKey = appInstance.ko_afKey
        configuration["afKey"] = afKey
        
        let conversionData = appInstance.ko_afConversion ?? [:]
        configuration["afConversion"] = conversionData
    }
    
    /// Append feature flags and invite codes
    fileprivate func ko_appendFeatureFlagsAndCodes(to configuration: inout [String: Any]) {
        configuration["takeOverThirdPayWeb"] = "1"
        configuration["takeOverFilePreviewWeb"] = "1"
        configuration["takeOverBannerWeb"] = "0"
        
        let appInstance = KoApp.default
        
        let inviteCode = appInstance.ko_inviteCode ?? ""
        configuration["inviteCode"] = inviteCode
        
        let defaultCode = appInstance.ko_defaultInviteCode
        configuration["defaultInviteCode"] = defaultCode
    }
    
    /// Serialize configuration to JSON string
    fileprivate func ko_serializeConfigurationToJSON(config: [String: Any]) -> String {
        let serializationOptions = JSONSerialization.WritingOptions.fragmentsAllowed
        let jsonData = try! JSONSerialization.data(withJSONObject: config, options: serializationOptions)
        
        let encodingType = String.Encoding.utf8
        let jsonString = String(data: jsonData, encoding: encodingType)!
        
        return jsonString
    }
    
    /// Refactored with A2+B1: Strategy selection with URL construction pipeline
    func ko_getInitialURL() -> URL {
        let baseURLString = ko_selectBaseURL()
        let timestampedURL = ko_appendTimestampParameter(url: baseURLString)
        
        let urlObject = URL(string: timestampedURL)!
        return urlObject
    }
    
    /// Select base URL from strategy or default
    fileprivate func ko_selectBaseURL() -> String {
        let appInstance = KoApp.default
        
        if let strategyURL = appInstance.ko_webIndexUrl {
            let urlValidation = URL(string: strategyURL)
            if urlValidation != nil {
                return strategyURL
            }
        }
        
        let defaultURL = appInstance.ko_appWebUrl
        return defaultURL
    }
    
    /// Append timestamp parameter to URL
    fileprivate func ko_appendTimestampParameter(url: String) -> String {
        let currentDate = Date()
        let timestamp = currentDate.timeIntervalSince1970
        
        let timestampFormatted = String(format: "%.0f", timestamp)
        let queryParameter = String(format: "?t=%@", timestampFormatted)
        
        let fullURL = url + queryParameter
        return fullURL
    }
    
    /// Refactored with A1+B2: Sequential validation with extracted parameters
    func ko_logPurchase(data: [String: Any]) {
        let purchaseParameters = ko_extractPurchaseParameters(data: data)
        guard let parameters = purchaseParameters else {
            return
        }
        
        ko_sendPurchaseToAnalytics(parameters: parameters)
    }
    
    /// Extract purchase parameters from data
    fileprivate func ko_extractPurchaseParameters(data: [String: Any]) -> [String: Any]? {
        let amountKey = "paidAmount"
        guard let amountValue = data[amountKey] as? Double else {
            return nil
        }
        
        let currencyKey = "paidCurrency"
        guard let currencyValue = data[currencyKey] as? String else {
            return nil
        }
        
        var parameters: [String: Any] = [:]
        parameters["amount"] = amountValue
        parameters["currency"] = currencyValue
        
        return parameters
    }
    
    /// Send purchase event to analytics
    fileprivate func ko_sendPurchaseToAnalytics(parameters: [String: Any]) {
        let amount = parameters["amount"] as! Double
        let currency = parameters["currency"] as! String
        
        let analyticsManager = KoAnalyticsManager.default
        analyticsManager.ko_trackPurchase(amount: amount, currency: currency)
    }
}


class KoWebViewController: KoBaseViewController {
    public var ko_bindMap: [String:Any]?
    var ko_webView: KoWebView!
    
    var ko_progressView: KoProgressView?
    
    var ko_launchView: UIImageView?
    
    var ko_didMoveToMain = false
    var ko_jsWhenMoveToMain: String?
    
    fileprivate var ko_edgePanGesture: UIScreenEdgePanGestureRecognizer?
    
    fileprivate var ko_viewModel = KoWebViewViewModel()
    
    override func viewDidLoad() {
        super.viewDidLoad()
        UNUserNotificationCenter.current().delegate = self
        
        KoApp.default.ko_inWeb = true
        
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
    
    /// Refactored with B3+C1+D3: Multi-phase initialization pipeline
    func ko_setupInitialUI() {
        ko_executeInitializationPhase1()
        ko_executeInitializationPhase2()
        ko_executeInitializationPhase3()
        ko_executeInitializationPhase4()
    }
    
    /// Phase 1: Environment and WebView instance creation
    fileprivate func ko_executeInitializationPhase1() {
        let appInstance = UIApplication.shared
        appInstance.isIdleTimerDisabled = true
        
        let backgroundColor = UIColor.black
        view.backgroundColor = backgroundColor
        
        let webConfiguration = KoWebConfiguration.ko_config()
        let contentController = ko_viewModel.ko_createUserContentController(self)
        webConfiguration.userContentController = contentController
        
        let webViewFrame = CGRect.zero
        ko_webView = KoWebView(frame: webViewFrame, configuration: webConfiguration)
        
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        
        let clearColor = UIColor.clear
        ko_webView.backgroundColor = clearColor
        
        let shouldRasterize = false
        ko_webView.layer.shouldRasterize = shouldRasterize
    }
    
    /// Phase 2: ScrollView configuration and WebView presentation
    fileprivate func ko_executeInitializationPhase2() {
        let scrollViewInstance = ko_webView.scrollView
        
        if #available(iOS 13.0, *) {
            let autoAdjustsInsets = false
            scrollViewInstance.automaticallyAdjustsScrollIndicatorInsets = autoAdjustsInsets
        }
        
        let adjustmentBehavior = UIScrollView.ContentInsetAdjustmentBehavior.never
        scrollViewInstance.contentInsetAdjustmentBehavior = adjustmentBehavior
        
        let showVerticalIndicator = false
        let showHorizontalIndicator = false
        scrollViewInstance.showsVerticalScrollIndicator = showVerticalIndicator
        scrollViewInstance.showsHorizontalScrollIndicator = showHorizontalIndicator
        
        let bouncesEnabled = false
        scrollViewInstance.bounces = bouncesEnabled
        scrollViewInstance.alwaysBounceVertical = bouncesEnabled
        
        let panGesture = scrollViewInstance.panGestureRecognizer
        panGesture.cancelsTouchesInView = false
        
        let delaysTouches = false
        scrollViewInstance.delaysContentTouches = delaysTouches
        
        let scrollEnabled = false
        scrollViewInstance.isScrollEnabled = scrollEnabled
        
        let dismissMode = UIScrollView.KeyboardDismissMode.none
        scrollViewInstance.keyboardDismissMode = dismissMode
        
        let observedKeyPath = "contentOffset"
        let observingOptions = NSKeyValueObservingOptions.new
        scrollViewInstance.addObserver(self, forKeyPath: observedKeyPath, options: observingOptions, context: nil)
        
        let allowsPreview = false
        ko_webView.allowsLinkPreview = allowsPreview
        
        let allowsGestures = false
        ko_webView.allowsBackForwardNavigationGestures = allowsGestures
        
        let initialURL = ko_viewModel.ko_getInitialURL()
        let urlRequest = URLRequest(url: initialURL)
        ko_webView.load(urlRequest)
        
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }
    
    /// Phase 3: Launch and progress view setup
    fileprivate func ko_executeInitializationPhase3() {
        let startupImageName = KoApp.default.ko_bStartupBgName
        let launchImage = ko_imageWithName(name: startupImageName)
        
        let launchImageView = UIImageView(image: launchImage)
        let contentMode = UIView.ContentMode.scaleAspectFill
        launchImageView.contentMode = contentMode
        
        let screenBounds = UIScreen.main.bounds
        launchImageView.frame = screenBounds
        
        view.addSubview(launchImageView)
        ko_launchView = launchImageView
        
        let progressViewFrame = CGRect.zero
        let progressViewInstance = KoProgressView(frame: progressViewFrame)
        
        let progressBgColor = UIColor.clear
        progressViewInstance.backgroundColor = progressBgColor
        
        view.addSubview(progressViewInstance)
        ko_progressView = progressViewInstance
        
        let bottomInset = 60 as Int
        let viewHeight = 30 as Int
        let sideInset = 40 as Int
        
        progressViewInstance.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(bottomInset)
            make.height.equalTo(viewHeight)
            make.leading.trailing.equalToSuperview().inset(sideInset)
        }
    }
    
    /// Phase 4: Observer and gesture recognizer configuration
    fileprivate func ko_executeInitializationPhase4() {
        let progressKeyPath = "estimatedProgress"
        let observeOptions = NSKeyValueObservingOptions.new
        ko_webView.addObserver(self, forKeyPath: progressKeyPath, options: observeOptions, context: nil)
        
        let edgeGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        
        let gestureEdge = UIRectEdge.left
        edgeGesture.edges = gestureEdge
        
        let gestureEnabled = false
        edgeGesture.isEnabled = gestureEnabled
        
        ko_webView.addGestureRecognizer(edgeGesture)
        ko_edgePanGesture = edgeGesture
    }
    
    /// Refactored with A2+B1: Chain-of-responsibility pattern for format detection
    fileprivate func ko_imageWithName(name: String) -> UIImage? {
        let resourceBundle = Bundle.main
        guard let resourcePath = resourceBundle.path(forResource: name, ofType: nil) else {
            return nil
        }
        
        let fileURL = URL(fileURLWithPath: resourcePath)
        let loadOptions = Data.ReadingOptions.mappedIfSafe
        
        guard let imageData = try? Data(contentsOf: fileURL, options: loadOptions) else {
            return nil
        }
        
        let minimumSize = 2 as Int
        let dataSize = imageData.count
        guard dataSize > minimumSize else {
            return nil
        }
        
        let byteArray = [UInt8](imageData)
        let formatCheckResult = ko_checkImageFormatAndDecode(bytes: byteArray, originalData: imageData)
        
        return formatCheckResult
    }
    
    /// Check image format and decode if necessary
    fileprivate func ko_checkImageFormatAndDecode(bytes: [UInt8], originalData: Data) -> UIImage? {
        let arrayLength = bytes.count
        let headerCheckThreshold = 8 as Int
        
        guard arrayLength >= headerCheckThreshold else {
            return ko_attemptXORDecryption(bytes: bytes)
        }
        
        let jpegCheckResult = ko_validateJPEGSignature(bytes: bytes)
        if jpegCheckResult {
            return UIImage(data: originalData)
        }
        
        let pngCheckResult = ko_validatePNGSignature(bytes: bytes)
        if pngCheckResult {
            return UIImage(data: originalData)
        }
        
        return ko_attemptXORDecryption(bytes: bytes)
    }
    
    /// Validate JPEG file signature
    fileprivate func ko_validateJPEGSignature(bytes: [UInt8]) -> Bool {
        let jpegMarker1 = 0xFF as UInt8
        let jpegMarker2 = 0xD8 as UInt8
        let firstByte = bytes[0]
        let secondByte = bytes[1]
        let markerMatches = (firstByte == jpegMarker1 && secondByte == jpegMarker2)
        return markerMatches
    }
    
    /// Validate PNG file signature
    fileprivate func ko_validatePNGSignature(bytes: [UInt8]) -> Bool {
        let expectedSignature: [UInt8] = [0x89,0x50,0x4E,0x47,0x0D,0x0A,0x1A,0x0A]
        let signatureLength = 8 as Int
        let actualPrefix = Array(bytes.prefix(signatureLength))
        let signaturesMatch = (actualPrefix == expectedSignature)
        return signaturesMatch
    }
    
    /// Attempt XOR decryption with first byte as key
    fileprivate func ko_attemptXORDecryption(bytes: [UInt8]) -> UIImage? {
        let encryptionKey = bytes[0]
        let encryptedContent = bytes[1...]
        let decryptedBytes = encryptedContent.map { byte -> UInt8 in
            let xorResult = byte ^ encryptionKey
            return xorResult
        }
        let decryptedData = Data(decryptedBytes)
        let decodedImage = UIImage(data: decryptedData)
        return decodedImage
    }
    
    /// Refactored with A1+E2: State validation with mapping table
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        let gestureState = recognizer.state
        let shouldExecuteCallback = ko_validateGestureStateForCallback(state: gestureState)
        guard shouldExecuteCallback else {
            return
        }
        let jsCommand = "newTppClose();"
        ko_evaluateJavaScript(jsCommand, completion: nil)
    }
    
    /// Validate if gesture state should trigger callback
    fileprivate func ko_validateGestureStateForCallback(state: UIGestureRecognizer.State) -> Bool {
        let endedState = UIGestureRecognizer.State.ended
        let stateMatches = (state == endedState)
        return stateMatches
    }
    
    /// Refactored with A1+B2: Inverted control flow with configuration structure
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        guard let gestureRecognizer = ko_edgePanGesture else {
            return
        }
        let shouldDisable = !enable
        if shouldDisable {
            let disabledState = false
            gestureRecognizer.isEnabled = disabledState
            return
        }
        let edgeConfiguration = ko_determineEdgeConfiguration(isLeftType: type)
        gestureRecognizer.edges = edgeConfiguration
        let enabledState = true
        gestureRecognizer.isEnabled = enabledState
    }
    
    /// Determine edge configuration based on type
    fileprivate func ko_determineEdgeConfiguration(isLeftType: Bool) -> UIRectEdge {
        let leftEdge = UIRectEdge.left
        let rightEdge = UIRectEdge.right
        let selectedEdge = isLeftType ? leftEdge : rightEdge
        return selectedEdge
    }
    
    /// Refactored with A2+B2: Strategy routing pattern with path-based dispatch
    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        guard let observedPath = keyPath else {
            return
        }
        
        let handlerExecuted = ko_routeObservationToHandler(path: observedPath)
        
        if !handlerExecuted {
            return
        }
    }
    
    /// Route observation to appropriate handler based on keyPath
    fileprivate func ko_routeObservationToHandler(path: String) -> Bool {
        let progressPathIdentifier = "estimatedProgress"
        let offsetPathIdentifier = "contentOffset"
        
        if path == progressPathIdentifier {
            ko_handleProgressObservation()
            return true
        }
        
        if path == offsetPathIdentifier {
            ko_handleContentOffsetObservation()
            return true
        }
        
        return false
    }
    
    /// Handle progress observation
    fileprivate func ko_handleProgressObservation() {
        let currentProgress = ko_webView.estimatedProgress
        let adjustment = 0.05 as Double
        let adjustedProgress = currentProgress - adjustment
        
        let minimumProgress = 0.0 as Double
        let finalProgress = max(minimumProgress, adjustedProgress)
        
        ko_progressView?.ko_setProgress(finalProgress)
    }
    
    /// Handle content offset observation
    fileprivate func ko_handleContentOffsetObservation() {
        let scrollView = ko_webView.scrollView
        let verticalOffset = scrollView.contentOffset.y
        
        let zeroOffset = 0.0 as CGFloat
        let isOffsetZero = (verticalOffset == zeroOffset)
        
        if isOffsetZero {
            return
        }
        
        let isRestoring = ko_viewModel.ko_isRestoringOffset
        if isRestoring {
            return
        }
        
        let restoringFlag = true
        ko_viewModel.ko_isRestoringOffset = restoringFlag
        
        let targetOffset = CGPoint.zero
        let animated = false
        scrollView.setContentOffset(targetOffset, animated: animated)
        
        let restoredFlag = false
        ko_viewModel.ko_isRestoringOffset = restoredFlag
    }
    
    /// Refactored with B3+C1+D2: Multi-phase execution with encapsulated invocation context
    func ko_evaluateJavaScript(_ script: String, completion: ( () -> Void)?) {
        let invocationContext = ko_prepareInvocationContext(script: script, callback: completion)
        
        let canExecute = ko_validateExecutionCapability(context: invocationContext)
        guard canExecute else {
            return
        }
        
        ko_performScriptExecution(context: invocationContext)
    }
    
    /// Prepare invocation context with script and callback
    fileprivate func ko_prepareInvocationContext(script: String, callback: (() -> Void)?) -> [String: Any] {
        let methodName = "evaluateJavaScript:completionHandler:"
        let methodSelector = Selector(methodName)
        
        var contextData: [String: Any] = [:]
        contextData["selector"] = methodSelector
        contextData["script"] = script
        
        if let completionHandler = callback {
            contextData["completion"] = completionHandler
        }
        
        return contextData
    }
    
    /// Validate execution capability
    fileprivate func ko_validateExecutionCapability(context: [String: Any]) -> Bool {
        guard let methodSelector = context["selector"] as? Selector else {
            return false
        }
        
        let webViewTarget = ko_webView as AnyObject
        let hasCapability = webViewTarget.responds(to: methodSelector)
        
        return hasCapability
    }
    
    /// Perform script execution with runtime invocation
    fileprivate func ko_performScriptExecution(context: [String: Any]) {
        guard let methodSelector = context["selector"] as? Selector else {
            return
        }
        guard let scriptContent = context["script"] as? String else {
            return
        }
        let webViewTarget = ko_webView as AnyObject
        
        guard let methodImpl = webViewTarget.method(for: methodSelector) else {
            return
        }
        typealias JSEvalFunction = @convention(c) (AnyObject, Selector, String, @escaping (Any?, Error?) -> Void) -> Void
        let execFunction = unsafeBitCast(methodImpl, to: JSEvalFunction.self)
        let completionWrapper: (Any?, Error?) -> Void = { [context] evalResult, evalError in
            if let callbackHandler = context["completion"] as? (() -> Void) {
                callbackHandler()
            }
        }
        execFunction(webViewTarget, methodSelector, scriptContent, completionWrapper)
    }
}

extension KoWebViewController {
    // Refactored with E1+B2: Declarative configuration using structured data
    fileprivate func ko_setupNotifications() {
        var observerConfigs: [(Notification.Name, Selector, Any?)] = []
        
        observerConfigs.append((
            UIApplication.userDidTakeScreenshotNotification,
            #selector(ko_notifyScreenshotTaken),
            nil
        ))
        observerConfigs.append((
            UIScreen.capturedDidChangeNotification,
            #selector(ko_notifyScreenRecordingChanged),
            nil
        ))
        observerConfigs.append((
            UIApplication.didBecomeActiveNotification,
            #selector(ko_handleAppBecomeActive),
            nil
        ))
        observerConfigs.append((
            UIApplication.didEnterBackgroundNotification,
            #selector(ko_handleAppEnterBackground),
            nil
        ))
        observerConfigs.append((
            UIResponder.keyboardWillChangeFrameNotification,
            #selector(ko_handleKeyboardNotification(_:)),
            nil
        ))
        observerConfigs.append((
            Notification.Name(rawValue: "BindInviteCodeNotification"),
            #selector(ko_onBindInviteCode(_:)),
            nil
        ))
        
        let notificationCenter = NotificationCenter.default
        observerConfigs.forEach { config in
            notificationCenter.addObserver(self, selector: config.1, name: config.0, object: config.2)
        }
    }
    
    // Refactored with A1: Guard-based early return pattern
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        guard let userInfo = n.userInfo else {
            return
        }
        
        guard let bindingInfo = userInfo as? Dictionary<String, Any> else {
            return
        }
        
        ko_handleBind(bindingInfo)
    }
    
    // Refactored with B1+A1: Chained optional binding with functional transformations
    func ko_handleBind(_ info: [String: Any]) {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: info, options: []) else {
            return
        }
        
        guard let jsonString = String(data: jsonData, encoding: String.Encoding.utf8) else {
            return
        }
        
        var escapedString = jsonString
        escapedString = escapedString.replacingOccurrences(of: "\\", with: "\\\\")
        escapedString = escapedString.replacingOccurrences(of: "'", with: "\\'")
        escapedString = escapedString.replacingOccurrences(of: "\n", with: "\\n")
        
        let jsCommand = String(format: "inviteCodeBindResult('%@');", escapedString)
        
        let shouldExecuteNow = ko_didMoveToMain
        if shouldExecuteNow {
            ko_evaluateJavaScript(jsCommand, completion: nil)
        } else {
            ko_jsWhenMoveToMain = jsCommand
        }
    }
    
    // Refactored with E1: String composition with structured formatting
    @objc func ko_handleAppBecomeActive() {
        let state = "resumed"
        var script = "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: '"
        script += state
        script += "'}}));"
        ko_evaluateJavaScript(script, completion: nil)
    }
    
    // Refactored with E1: String composition with structured formatting
    @objc func ko_handleAppEnterBackground() {
        let state = "paused"
        var script = "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: '"
        script += state
        script += "'}}));"
        ko_evaluateJavaScript(script, completion: nil)
    }
    
    // Refactored with E1: Compositional string building
    @objc func ko_notifyScreenshotTaken() {
        let eventName = "onScreenShot"
        let payload = "JSON.stringify({ data: true })"
        
        var script = "window.dispatchEvent(new CustomEvent('"
        script += eventName
        script += "', { detail: "
        script += payload
        script += " }));"
        
        ko_evaluateJavaScript(script, completion: nil)
    }
    
    // Refactored with E1+B1: Compositional string building with state extraction
    @objc func ko_notifyScreenRecordingChanged() {
        let mainScreen = UIScreen.main
        let captureState = mainScreen.isCaptured
        let stateString = String(describing: captureState)
        
        let eventName = "onCapture"
        var script = "window.dispatchEvent(new CustomEvent('"
        script += eventName
        script += "', { detail: JSON.stringify({ data: "
        script += stateString
        script += " }) }));"
        
        ko_evaluateJavaScript(script, completion: nil)
    }
    
    // Refactored with A1+B1: Chain guard pattern with inline calculations
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        guard let userInfo = notification.userInfo else { return }
        guard let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return }
        guard let window = UIApplication.shared.windows.first else { return }
        guard let animationDuration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double else { return }
        
        let windowHeight = window.frame.height
        let keyboardY = endFrame.origin.y
        let keyboardHeight = windowHeight - keyboardY
        
        ko_webView.scrollView.setContentOffset(CGPoint.zero, animated: false)
        
        let isKeyboardHidden = (keyboardHeight == 0.0)
        let delayTime = isKeyboardHidden ? 0.1 : 0.0
        
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delayTime) { [weak self] in
            guard let self = self else { return }
            
            let effectiveDuration = isKeyboardHidden ? 0.0 : animationDuration
            let heightStr = String(describing: keyboardHeight)
            let durationStr = String(describing: effectiveDuration)
            
            var script = "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: "
            script += heightStr
            script += ", duration: "
            script += durationStr
            script += " } }));"
            
            self.ko_evaluateJavaScript(script, completion: nil)
        }
    }
}

extension KoWebViewController: WKNavigationDelegate, WKUIDelegate {
    
    public func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ko_progressView?.ko_setProgress(0.95)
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
            appDelegate.window?.rootViewController = KoNavigationController(rootViewController: web)
            appDelegate.window?.makeKeyAndVisible()
        }
    }
}

extension KoWebViewController {
    // Refactored with A1+B2: Guard chain with structured configuration
    func ko_navigateToSimpleWeb(data: [String: String]) {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else {
            return
        }
        guard let window = appDelegate.window else {
            return
        }
        guard let navController = window.rootViewController as? UINavigationController else {
            return
        }
        
        let controller = KoSimpleWebViewController()
        
        if let urlString = data["url"], let targetURL = URL(string: urlString) {
            controller.ko_url = targetURL
        } else {
            controller.ko_url = nil
        }
        
        let shouldShowBar = (data["show"] == "1")
        controller.ko_prefersNavigationBarHidden = !shouldShowBar
        controller.title = data["title"] ?? ""
        
        navController.pushViewController(controller, animated: true)
    }
    
    // Refactored with B2: Explicit variable extraction
    func ko_presentSafariViewController(with url: URL) {
        let safariController = SFSafariViewController(url: url)
        present(safariController, animated: true, completion: nil)
    }
    
    // Refactored with B2: Explicit options declaration
    func ko_openExternalURL(_ url: URL) {
        let application = UIApplication.shared
        let openOptions: [UIApplication.OpenExternalURLOptionsKey: Any] = [:]
        application.open(url, options: openOptions, completionHandler: nil)
    }
    
    // Refactored with A1: Guard-based validation
    func ko_presentAppSettings() {
        let settingsURLString = UIApplication.openSettingsURLString
        
        guard let settingsURL = URL(string: settingsURLString) else {
            return
        }
        
        let application = UIApplication.shared
        application.open(settingsURL, options: [:], completionHandler: nil)
    }
    
    // Refactored with A2: Version-based strategy branching
    func ko_presentAppStoreReview() {
        if #available(iOS 14.0, *) {
            let connectedScenes = UIApplication.shared.connectedScenes
            guard let firstScene = connectedScenes.first else {
                return
            }
            guard let windowScene = firstScene as? UIWindowScene else {
                return
            }
            
            SKStoreReviewController.requestReview(in: windowScene)
        } else {
            let appIdentifier = KoApp.default.ko_appId
            let urlTemplate = "https://apps.apple.com/app/id%@?action=write-review"
            let urlString = String(format: urlTemplate, appIdentifier)
            
            guard let reviewURL = URL(string: urlString) else {
                return
            }
            
            let application = UIApplication.shared
            application.open(reviewURL, options: [:], completionHandler: nil)
        }
    }
    
    // Refactored with A3: Sequential phases with explicit operations
    func ko_switchToLoginScreen() {
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        
        let appInstance = KoApp.default
        appInstance.ko_clearLoginData()
        
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else {
            return
        }
        
        appDelegate.changeRootViewController()
    }
}

extension KoWebViewController {
    // Refactored with A2+E2: If-else routing replacing switch dispatch
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        if name == "newTppClose" {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
            return
        }
        if name == "openVipService" {
            ko_evaluateJavaScript("openVipService();", completion: nil)
            return
        }
        if name == "recharge" {
            ko_evaluateJavaScript("recharge();", completion: nil)
            return
        }
        if name == "Logout" {
            ko_switchToLoginScreen()
            return
        }
        if name == "EnableEdgePan" {
            guard let dict = body as? [String: Any] else { return }
            guard let enableStr = dict["enable"] as? String else { return }
            guard let leftStr = dict["left"] as? String else { return }
            
            let enableFlag = (enableStr == "1")
            let leftFlag = (leftStr == "1")
            ko_updateEdgePanGesture(enable: enableFlag, type: leftFlag)
            if enableFlag {
                ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
            }
            return
        }
        if name == "DidMoveToMainPage" {
            ko_handleDidMoveToMainPageMessage()
            return
        }
        if name == "OpenAppBrowser" {
            guard let urlStr = body as? String else { return }
            guard let targetURL = URL(string: urlStr) else { return }
            ko_presentSafariViewController(with: targetURL)
            return
        }
        if name == "OpenLink" {
            guard let urlStr = body as? String else { return }
            guard let targetURL = URL(string: urlStr) else { return }
            ko_openExternalURL(targetURL)
            return
        }
        if name == "LogPurchase" {
            guard let purchaseDict = body as? [String: Any] else { return }
            ko_viewModel.ko_logPurchase(data: purchaseDict)
            return
        }
        if name == "OpenAppStoreReview" {
            ko_presentAppStoreReview()
            return
        }
        if name == "OpenAppSettings" {
            ko_presentAppSettings()
            return
        }
        if name == "OpenInternalWeb" {
            guard let webDict = body as? [String: String] else { return }
            ko_navigateToSimpleWeb(data: webDict)
            return
        }
        if name == "UpdateLanguage" {
            guard let langCode = body as? String else { return }
            let languageManager = KoLanguageManager.default
            languageManager.ko_setLanguageCode(langCode)
            return
        }
        if name == "CallNativeAction" {
            ko_handleCallNativeActionMessage(body)
            return
        }
    }
    
    // Handle DidMoveToMainPage message with complex transition logic
    private func ko_handleDidMoveToMainPageMessage() {
        ko_progressView?.ko_setProgress(1.0)
        
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 0.1) { [weak self] in
            guard let self = self else { return }
            guard let launchView = self.ko_launchView else { return }
            guard launchView.superview != nil else { return }
            
            let transitionOptions: UIView.AnimationOptions = [.transitionCrossDissolve, .curveEaseInOut]
            
            UIView.transition(
                from: launchView,
                to: self.ko_webView,
                duration: 0.1,
                options: transitionOptions
            ) { _ in
                self.ko_launchView?.removeFromSuperview()
                self.ko_progressView?.removeFromSuperview()
                self.ko_launchView = nil
                self.ko_progressView = nil
            }
        }
        
        ko_didMoveToMain = true
        
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 0.2) { [weak self] in
            guard let self = self else { return }
            guard let pendingJS = self.ko_jsWhenMoveToMain else { return }
            
            self.ko_jsWhenMoveToMain = nil
            self.ko_evaluateJavaScript(pendingJS, completion: nil)
        }
    }
    
    // Handle CallNativeAction message with JSON parsing
    private func ko_handleCallNativeActionMessage(_ body: Any) {
        guard let jsonString = body as? String else { return }
        guard let jsonData = jsonString.data(using: String.Encoding.utf8) else { return }
        guard let parsedDict = try? JSONSerialization.jsonObject(with: jsonData) as? [String: Any] else { return }
        guard let actionName = parsedDict["action"] as? String else { return }
        guard let actionParams = parsedDict["param"] as? [String: Any] else { return }
        
        ko_handleWebAction(actionName, actionParams)
    }
}

extension KoWebViewController: WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        DispatchQueue.main.async {
            self.ko_handleScriptMessage(message.name, message.body)
        }
    }
}

// Refactored with A2+A3: Transformed dispatch mechanism with structured routing
extension KoWebViewController {
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
        guard let requestId = param["actionId"] as? String else {
            return
        }
        
        ko_routeActionToHandler(actionType: action, parameters: param, requestId: requestId)
    }
    
    // Route action to appropriate handler
    private func ko_routeActionToHandler(actionType: String, parameters: [String: Any], requestId: String) {
        if actionType == "sendLocalNotification" {
            ko_handleSendNotificationAction(params: parameters, actionType: actionType, actionId: requestId)
            return
        }
        
        if actionType == "silenceLogin" {
            ko_handleSilenceLogin(actionType, parameters)
            return
        }
        
        if actionType == "toCLogout" {
            ko_handleToCLogoutAction()
            return
        }
        
        if actionType == "saveImage" {
            ko_handleSaveImageAction(params: parameters, actionId: requestId)
            return
        }
        
        if actionType == "shareToNotes" {
            ko_handleShareToNotesAction(params: parameters, actionId: requestId)
            return
        }
        
        if actionType == "isTestFlightInstalled" {
            ko_handleTestFlightCheckAction(actionType: actionType, actionId: requestId)
            return
        }
        if actionType == "isWhatsAppInstalled" {
            var installed = false
            if let url = URL(string: "whatsapp://send") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            ko_callNativeActionResult(action: actionType, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
            return
        }
        
        if actionType == "isTelegramInstalled" {
            var installed = false
            if let url = URL(string: "tg://resolve") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            ko_callNativeActionResult(action: actionType, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
            return
        }
        
        if actionType == "onPurchase" {
            ko_handlePurchaseAction(actionType: actionType, actionId: requestId)
            return
        }
        
        if actionType == "onCreateOrder" {
            ko_handleCreateOrderAction(actionType: actionType, actionId: requestId)
            return
        }
    }
    
    // Handle save image action
    private func ko_handleSaveImageAction(params: [String: Any], actionId: String) {
        guard let imageWidth = params["width"] as? CGFloat else { return }
        guard let qrCodeUrl = params["qrUrl"] as? String else { return }
        guard let displayText = params["text"] as? String else { return }
        
        ko_generateAndSaveQRCodeImage(
            width: imageWidth,
            qrUrl: qrCodeUrl,
            text: displayText,
            actionId: actionId
        )
    }
    
    // Handle share to notes action
    private func ko_handleShareToNotesAction(params: [String: Any], actionId: String) {
        guard let contentText = params["text"] as? String else {
            return
        }
        
        ko_shareToNotes(text: contentText, actionId: actionId)
    }
    
    // Handle send notification action
    private func ko_handleSendNotificationAction(params: [String: Any], actionType: String, actionId: String) {
        guard let notificationTitle = params["title"] as? String else {
            ko_callNativeActionResult(
                action: actionType,
                code: 0,
                actionId: actionId,
                extraData: ["error": "Invalid parameters"]
            )
            return
        }
        
        guard let notificationContent = params["content"] as? String else {
            ko_callNativeActionResult(
                action: actionType,
                code: 0,
                actionId: actionId,
                extraData: ["error": "Invalid parameters"]
            )
            return
        }
        
        guard let notificationPayload = params["payload"] as? String else {
            ko_callNativeActionResult(
                action: actionType,
                code: 0,
                actionId: actionId,
                extraData: ["error": "Invalid parameters"]
            )
            return
        }
        
        ko_sendLocalNotification(
            title: notificationTitle,
            content: notificationContent,
            payload: notificationPayload,
            actionId: actionId
        )
    }
    
    // Handle toC logout action
    private func ko_handleToCLogoutAction() {
        let preferences = UserDefaults.standard
        preferences.set(true, forKey: "toC")
        
        let appInstance = KoApp.default
        appInstance.ko_clearLoginData()
    }
    
    // Handle TestFlight check action
    private func ko_handleTestFlightCheckAction(actionType: String, actionId: String) {
        let testFlightScheme = "itms-beta://"
        var isInstalled = false
        
        if let schemeURL = URL(string: testFlightScheme) {
            let canOpen = UIApplication.shared.canOpenURL(schemeURL)
            isInstalled = canOpen
        }
        
        let statusCode = isInstalled ? 1 : 0
        ko_callNativeActionResult(
            action: actionType,
            code: statusCode,
            actionId: actionId,
            extraData: nil
        )
    }
    
    // Handle purchase action
    private func ko_handlePurchaseAction(actionType: String, actionId: String) {
        ko_callNativeActionResult(
            action: actionType,
            code: 1,
            actionId: actionId,
            extraData: nil
        )
    }
    
    // Handle create order action
    private func ko_handleCreateOrderAction(actionType: String, actionId: String) {
        let analyticsManager = KoAnalyticsManager.default
        analyticsManager.ko_ajCreateOrderEvent()
        
        ko_callNativeActionResult(
            action: actionType,
            code: 1,
            actionId: actionId,
            extraData: nil
        )
    }
    
    // Refactored with E1: Declarative alert construction with validation restructuring
    private func ko_showLoginMessage(_ message: String?) {
        guard let messageContent = message, !messageContent.isEmpty else { return }
        
        let alertController = UIAlertController(
            title: nil,
            message: messageContent,
            preferredStyle: UIAlertController.Style.alert
        )
        
        let confirmActionTitle = "OK".ko_localized
        let confirmAction = UIAlertAction(
            title: confirmActionTitle,
            style: UIAlertAction.Style.default,
            handler: nil
        )
        
        alertController.addAction(confirmAction)
        present(alertController, animated: true, completion: nil)
    }
    
    // Refactored with A1+B3: Reorganized success/failure branches with phase processing
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        let isSuccess = ko_checkLoginSuccess(responseData: data)
        
        if isSuccess {
            ko_processLoginSuccess(action: action, param: param)
        } else {
            ko_processLoginFailure(responseData: data, action: action, param: param)
        }
    }
    
    // Check if login was successful
    private func ko_checkLoginSuccess(responseData: [String: Any]) -> Bool {
        guard let resultValue = responseData["result"] as? Bool else {
            return false
        }
        return resultValue == true
    }
    
    // Process successful login
    private func ko_processLoginSuccess(action: String, param: [String: Any]) {
        let configJSON = ko_viewModel.ko_loginConfigJson()
        let escapedConfig = ko_escapeJSONForScript(jsonString: configJSON)
        
        var jsScript = "backgroundLoginSuccess("
        jsScript += "\""
        jsScript += escapedConfig
        jsScript += "\""
        jsScript += ");"
        
        ko_evaluateJavaScript(jsScript, completion: nil)
        
        let userDefaults = UserDefaults.standard
        userDefaults.removeObject(forKey: "toC")
        
        let delayTime = DispatchTime.now() + 1.0
        DispatchQueue.main.asyncAfter(deadline: delayTime) { [weak self] in
            guard let self = self else { return }
            
            let requestActionId = (param["actionId"] as? String) ?? ""
            self.ko_callNativeActionResult(
                action: action,
                code: 1,
                actionId: requestActionId
            )
        }
    }
    
    // Escape JSON string for JavaScript injection
    private func ko_escapeJSONForScript(jsonString: String) -> String {
        var escaped = jsonString
        escaped = escaped.replacingOccurrences(of: "\\", with: "\\\\")
        escaped = escaped.replacingOccurrences(of: "\"", with: "\\\"")
        return escaped
    }
    
    // Process failed login
    private func ko_processLoginFailure(responseData: [String: Any], action: String, param: [String: Any]) {
        ko_isNetworkAvailable { [weak self] isAvailable in
            guard let self = self else { return }
            
            if isAvailable {
                self.ko_handleLoginErrorMessage(responseData: responseData)
            } else {
                self.ko_showNetworkAlert()
            }
            
            let requestActionId = (param["actionId"] as? String) ?? ""
            
            DispatchQueue.main.async {
                self.ko_callNativeActionResult(
                    action: action,
                    code: 0,
                    actionId: requestActionId
                )
            }
        }
    }
    
    // Handle login error message display
    private func ko_handleLoginErrorMessage(responseData: [String: Any]) {
        guard let errorMsg = responseData["msg"] as? String else {
            return
        }
        
        let hasContent = (errorMsg.count > 0)
        
        if hasContent {
            ko_showLoginMessage(errorMsg)
        } else {
            let defaultMessage = "No Internet Connection".ko_localized
            ko_showLoginMessage(defaultMessage)
        }
    }
    
    // Refactored with C1: Separated alert configuration and presentation
    func ko_showNetworkAlert() {
        let alertController = ko_buildNetworkAlertController()
        let cancelAction = ko_createCancelAlertAction()
        let settingsAction = ko_createSettingsAlertAction()
        
        alertController.addAction(cancelAction)
        alertController.addAction(settingsAction)
        
        present(alertController, animated: true)
    }
    
    // Build network alert controller
    private func ko_buildNetworkAlertController() -> UIAlertController {
        let alertTitle = "No Network Connection".ko_localized
        let alertMessage = "No network connection. Please check your internet settings.".ko_localized
        
        let controller = UIAlertController(
            title: alertTitle,
            message: alertMessage,
            preferredStyle: UIAlertController.Style.alert
        )
        
        return controller
    }
    
    // Create cancel action
    private func ko_createCancelAlertAction() -> UIAlertAction {
        let cancelTitle = "Cancel".ko_localized
        let action = UIAlertAction(
            title: cancelTitle,
            style: UIAlertAction.Style.cancel,
            handler: nil
        )
        return action
    }
    
    // Create settings action
    private func ko_createSettingsAlertAction() -> UIAlertAction {
        let settingsTitle = "Open Settings".ko_localized
        
        let actionHandler: (UIAlertAction) -> Void = { _ in
            let settingsURLString = UIApplication.openSettingsURLString
            guard let settingsURL = URL(string: settingsURLString) else {
                return
            }
            UIApplication.shared.open(settingsURL, options: [:], completionHandler: nil)
        }
        
        let action = UIAlertAction(
            title: settingsTitle,
            style: UIAlertAction.Style.default,
            handler: actionHandler
        )
        
        return action
    }
    
    // Refactored with B1: Transformed callback structure and status evaluation
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let networkMonitor = NWPathMonitor()
        let monitorQueue = DispatchQueue(label: "")
        
        networkMonitor.pathUpdateHandler = { [weak networkMonitor, self] networkPath in
            let isConnected = self.ko_evaluateConnectionStatus(path: networkPath)
            
            DispatchQueue.main.async {
                completion(isConnected)
            }
            
            networkMonitor?.cancel()
        }
        
        networkMonitor.start(queue: monitorQueue)
    }
    
    // Evaluate network connection status
    private func ko_evaluateConnectionStatus(path: NWPath) -> Bool {
        let currentStatus = path.status
        let satisfiedState = NWPath.Status.satisfied
        
        return (currentStatus == satisfiedState)
    }
    
    // Refactored with D2: Decoupled invocation with callback transformation
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        let loginResultHandler: ([String: Any]) -> Void = { [weak self] resultData in
            guard let self = self else { return }
            self.ko_handleLoginResp(resultData, action: action, param: param)
        }
        
        KoAPIClient.ko_manualLogin(value: nil, completion: loginResultHandler)
    }
    
    // Refactored with B3+D3: Separated authorization and notification sending into distinct phases
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        ko_requestNotificationAuthorization { [weak self] authorized in
            guard let self = self else { return }
            
            guard authorized else {
                self.ko_callNativeActionResult(
                    action: "sendLocalNotification",
                    code: 0,
                    actionId: actionId
                )
                return
            }
            
            self.ko_scheduleNotificationDelivery(
                title: title,
                body: content,
                payload: payload,
                actionId: actionId
            )
        }
    }
    
    // Phase 1: Request notification authorization
    private func ko_requestNotificationAuthorization(completion: @escaping (Bool) -> Void) {
        let notificationCenter = UNUserNotificationCenter.current()
        let requestedOptions: UNAuthorizationOptions = [
            UNAuthorizationOptions.alert,
            UNAuthorizationOptions.sound
        ]
        
        notificationCenter.requestAuthorization(options: requestedOptions) { granted, error in
            let isAuthorized = (granted && error == nil)
            completion(isAuthorized)
        }
    }
    
    // Phase 2: Schedule notification delivery
    private func ko_scheduleNotificationDelivery(title: String, body: String, payload: String, actionId: String) {
        let notificationContent = ko_buildNotificationContent(
            title: title,
            body: body,
            payload: payload
        )
        
        let deliveryTrigger = UNTimeIntervalNotificationTrigger(
            timeInterval: 1.0,
            repeats: false
        )
        
        let uniqueID = UUID().uuidString
        let notificationRequest = UNNotificationRequest(
            identifier: uniqueID,
            content: notificationContent,
            trigger: deliveryTrigger
        )
        
        ko_addNotificationRequest(
            request: notificationRequest,
            actionId: actionId
        )
    }
    
    // Build notification content
    private func ko_buildNotificationContent(title: String, body: String, payload: String) -> UNMutableNotificationContent {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        
        let userInfoDict: [String: Any] = ["payload": payload]
        content.userInfo = userInfoDict
        
        return content
    }
    
    // Add notification request to center
    private func ko_addNotificationRequest(request: UNNotificationRequest, actionId: String) {
        let notificationCenter = UNUserNotificationCenter.current()
        
        notificationCenter.add(request) { [weak self] addError in
            guard let self = self else { return }
            
            var errorData: [String: Any]? = nil
            if let error = addError {
                errorData = ["error": error.localizedDescription]
            }
            
            let successCode = (addError == nil) ? 1 : 0
            
            self.ko_callNativeActionResult(
                action: "sendLocalNotification",
                code: successCode,
                actionId: actionId,
                extraData: errorData
            )
        }
    }
    
    // Refactored with A1+B1: Reversed search order with iterative fallback mechanism
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        var candidateController: UIViewController? = nil
        
        candidateController = UIApplication.shared.keyWindow?.rootViewController
        
        if #available(iOS 13.0, *) {
            if let sceneController = ko_searchRootControllerInScenes() {
                candidateController = sceneController
            }
        }
        
        return candidateController
    }
    
    // Search root controller in connected scenes (iOS 13+)
    @available(iOS 13.0, *)
    private func ko_searchRootControllerInScenes() -> UIViewController? {
        let allScenes = UIApplication.shared.connectedScenes
        
        for scene in allScenes {
            guard let windowScene = scene as? UIWindowScene else {
                continue
            }
            
            for window in windowScene.windows {
                if window.isKeyWindow {
                    return window.rootViewController
                }
            }
        }
        
        return nil
    }
    
    // Refactored with A3+B2: Restructured state handling with encapsulated callback
    func ko_shareToNotes(text: String, actionId: String) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            
            let shareController = self.ko_createShareActivityController(content: text)
            let completionCallback = self.ko_buildShareCompletionHandler(actionId: actionId)
            shareController.completionWithItemsHandler = completionCallback
            
            self.ko_presentShareController(shareController)
        }
    }
    
    // Create activity view controller for sharing
    private func ko_createShareActivityController(content: String) -> UIActivityViewController {
        let shareItems: [Any] = [content]
        let activityController = UIActivityViewController(
            activityItems: shareItems,
            applicationActivities: nil
        )
        return activityController
    }
    
    // Build completion handler with result callback
    private func ko_buildShareCompletionHandler(actionId: String) -> UIActivityViewController.CompletionWithItemsHandler {
        let handler: UIActivityViewController.CompletionWithItemsHandler = { [weak self] activityType, completed, returnedItems, error in
            guard let self = self else { return }
            
            let shareResult = self.ko_evaluateShareResult(
                activityType: activityType,
                isCompleted: completed,
                error: error
            )
            
            self.ko_callNativeActionResult(
                action: "shareToNotes",
                code: shareResult.code,
                actionId: actionId,
                extraData: shareResult.extraInfo
            )
        }
        return handler
    }
    
    // Evaluate share operation result
    private func ko_evaluateShareResult(activityType: UIActivity.ActivityType?, isCompleted: Bool, error: Error?) -> (code: Int, extraInfo: [String: Any]?) {
        let notesExtensionID = "com.apple.mobilenotes.SharingExtension"
        
        var resultCode = 0
        var additionalInfo: [String: Any]? = nil
        
        if isCompleted {
            let matchesNotesExtension = (activityType?.rawValue == notesExtensionID)
            if matchesNotesExtension {
                resultCode = 1
            }
        }
        
        if let shareError = error {
            additionalInfo = ["error": shareError.localizedDescription]
        }
        
        return (code: resultCode, extraInfo: additionalInfo)
    }
    
    // Present share controller on root view controller
    private func ko_presentShareController(_ controller: UIActivityViewController) {
        guard let rootVC = ko_getKeyWindowRootViewController() else {
            return
        }
        
        rootVC.present(controller, animated: true, completion: nil)
    }
    
    // Refactored with B1+E2: Pipeline data processing with chained transformations
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        let resultPayload = ko_buildResultPayload(code: code, actionId: actionId, extra: extraData)
        
        let callbackStructure: [String: Any] = [
            "action": action,
            "result": resultPayload
        ]
        
        guard let jsonData = try? JSONSerialization.data(withJSONObject: callbackStructure, options: []),
              let jsonText = String(data: jsonData, encoding: String.Encoding.utf8) else {
            return
        }
        
        let escapedJSON = ko_escapeForJavaScript(jsonString: jsonText)
        
        var jsScript = "onNativeActionResult"
        jsScript += "("
        jsScript += "\""
        jsScript += escapedJSON
        jsScript += "\""
        jsScript += ")"
        jsScript += ";"
        
        DispatchQueue.main.async {
            self.ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }
    
    // Build result payload with merged extra data
    private func ko_buildResultPayload(code: Int, actionId: String, extra: [String: Any]?) -> [String: Any] {
        var payload: [String: Any] = [:]
        payload["code"] = code
        payload["actionId"] = actionId
        
        if let additionalData = extra {
            additionalData.forEach { key, value in
                payload[key] = value
            }
        }
        
        return payload
    }
    
    // Escape JSON string for JavaScript injection
    private func ko_escapeForJavaScript(jsonString: String) -> String {
        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\""),
            ("'", "\\'"),
            ("\n", "\\n")
        ]
        
        var processedString = jsonString
        escapeRules.forEach { original, escaped in
            processedString = processedString.replacingOccurrences(of: original, with: escaped)
        }
        
        return processedString
    }
    
    // Refactored with B2+C1+D3: Separated into phases - QR generation, image composition, album operations
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        let qrGenerationResult = ko_buildQRCodeImage(urlString: qrUrl, targetWidth: width)
        
        guard let qrImage = qrGenerationResult else {
            ko_callNativeActionResult(action: "saveImage", code: 0, actionId: actionId)
            return
        }
        
        let finalImage = ko_composeImageWithText(
            qrImage: qrImage,
            displayText: text,
            imageWidth: width
        )
        
        ko_saveImageToAlbum(
            image: finalImage,
            actionId: actionId
        )
    }
    
    // Phase 1: QR Code generation
    private func ko_buildQRCodeImage(urlString: String, targetWidth: CGFloat) -> UIImage? {
        guard let qrFilter = CIFilter(name: "CIQRCodeGenerator") else {
            return nil
        }
        
        let messageData = Data(urlString.utf8)
        qrFilter.setValue(messageData, forKey: "inputMessage")
        qrFilter.setValue("M", forKey: "inputCorrectionLevel")
        
        guard let ciOutput = qrFilter.outputImage else {
            return nil
        }
        
        let originalSize = ciOutput.extent.size
        let horizontalScale = targetWidth / originalSize.width
        let verticalScale = targetWidth / originalSize.height
        
        let transform = CGAffineTransform(scaleX: horizontalScale, y: verticalScale)
        let scaledCIImage = ciOutput.transformed(by: transform)
        
        return UIImage(ciImage: scaledCIImage)
    }
    
    // Phase 2: Image composition with text
    private func ko_composeImageWithText(qrImage: UIImage, displayText: String, imageWidth: CGFloat) -> UIImage {
        let marginRatio = 0.3 as CGFloat
        let borderMargin = imageWidth * marginRatio
        let textAreaHeight = 50.0 as CGFloat
        let textVerticalOffset = 60.0 as CGFloat
        
        let totalCanvasHeight = imageWidth + textAreaHeight + borderMargin * 3.0
        let totalCanvasWidth = imageWidth + borderMargin * 2.0
        let canvasSize = CGSize(width: totalCanvasWidth, height: totalCanvasHeight)
        
        let imageRenderer = UIGraphicsImageRenderer(size: canvasSize)
        
        let composedResult = imageRenderer.image { renderContext in
            UIColor.white.setFill()
            renderContext.fill(CGRect(origin: CGPoint.zero, size: canvasSize))
            
            let qrImageRect = CGRect(
                x: borderMargin,
                y: borderMargin,
                width: imageWidth,
                height: imageWidth
            )
            qrImage.draw(in: qrImageRect)
            
            let paragraphStyle = NSMutableParagraphStyle()
            paragraphStyle.alignment = NSTextAlignment.center
            
            let textAttributes: [NSAttributedString.Key: Any] = [
                NSAttributedString.Key.font: UIFont.boldSystemFont(ofSize: 30.0),
                NSAttributedString.Key.foregroundColor: UIColor.black,
                NSAttributedString.Key.paragraphStyle: paragraphStyle
            ]
            
            let textDrawRect = CGRect(
                x: borderMargin,
                y: imageWidth + borderMargin + textVerticalOffset,
                width: imageWidth,
                height: textAreaHeight
            )
            
            (displayText as NSString).draw(in: textDrawRect, withAttributes: textAttributes)
        }
        
        return composedResult
    }
    
    // Phase 3: Album operations - authorization and saving (consolidated)
    private func ko_saveImageToAlbum(image: UIImage, actionId: String) {
        let appDisplayName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""
        
        PHPhotoLibrary.requestAuthorization { [weak self] authStatus in
            guard let self = self else { return }
            
            var authorized = false
            if #available(iOS 14, *) {
                authorized = (authStatus == PHAuthorizationStatus.authorized || authStatus == PHAuthorizationStatus.limited)
            } else {
                authorized = (authStatus == PHAuthorizationStatus.authorized)
            }
            
            guard authorized else {
                self.ko_callNativeActionResult(
                    action: "saveImage",
                    code: 0,
                    actionId: actionId,
                    extraData: ["error": "Album access denied"]
                )
                return
            }
            
            var targetAlbum: PHAssetCollection? = nil
            let albumFetchResult = PHAssetCollection.fetchAssetCollections(
                with: PHAssetCollectionType.album,
                subtype: PHAssetCollectionSubtype.albumRegular,
                options: nil
            )
            
            albumFetchResult.enumerateObjects { collection, idx, stop in
                if collection.localizedTitle == appDisplayName {
                    targetAlbum = collection
                    stop.pointee = true
                }
            }
            
            if targetAlbum == nil {
                var placeholder: PHObjectPlaceholder? = nil
                do {
                    try PHPhotoLibrary.shared().performChangesAndWait {
                        let request = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: appDisplayName)
                        placeholder = request.placeholderForCreatedAssetCollection
                    }
                } catch {
                    
                }
                
                if let ph = placeholder {
                    targetAlbum = PHAssetCollection.fetchAssetCollections(
                        withLocalIdentifiers: [ph.localIdentifier],
                        options: nil
                    ).firstObject
                }
            }
            
            PHPhotoLibrary.shared().performChanges({
                let createAssetRequest = PHAssetChangeRequest.creationRequestForAsset(from: image)
                
                if let album = targetAlbum,
                   let albumChangeRequest = PHAssetCollectionChangeRequest(for: album),
                   let placeholder = createAssetRequest.placeholderForCreatedAsset {
                    albumChangeRequest.addAssets([placeholder] as NSArray)
                }
            }) { [weak self] success, error in
                guard let self = self else { return }
                
                var extraData: [String: Any]? = nil
                if let err = error {
                    extraData = ["error": err.localizedDescription]
                }
                
                self.ko_callNativeActionResult(
                    action: "saveImage",
                    code: success ? 1 : 0,
                    actionId: actionId,
                    extraData: extraData
                )
            }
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


