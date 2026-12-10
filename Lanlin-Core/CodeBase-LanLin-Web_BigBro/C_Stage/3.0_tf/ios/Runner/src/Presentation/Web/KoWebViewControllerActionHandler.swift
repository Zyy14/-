//
//  KoWebViewControllerActionHandler.swift
//  Swift-Web
//
//  Created by Refactor on 2026/01/16.
//

import UIKit
import Photos

/// WebViewController动作处理辅助类
class KoWebViewControllerActionHandler {
    weak var viewController: KoWebViewController?
    
    init(viewController: KoWebViewController) {
        self.viewController = viewController
    }
    
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        let messageName = name
        
        let enableEdgePanKey = "EnableEdgePan"
        let isEnableEdgePan = (messageName == enableEdgePanKey)
        
        if isEnableEdgePan {
            let bodyDicts = [body].compactMap { $0 as? [String: Any] }
            guard !bodyDicts.isEmpty else { return }
            let dict = bodyDicts[0]
            
            let enableKey = "enable"
            let enableValues = [dict[enableKey]].compactMap { $0 as? String }
            guard !enableValues.isEmpty else { return }
            let enable = enableValues[0]
            
            let leftKey = "left"
            let leftValues = [dict[leftKey]].compactMap { $0 as? String }
            guard !leftValues.isEmpty else { return }
            let isLeftEdge = leftValues[0]
            
            let enabledFlag = "1"
            let enableBool = (enable == enabledFlag)
            let leftBool = (isLeftEdge == enabledFlag)
            
            viewController?.ko_updateEdgePanGesture(enable: enableBool, type: leftBool)
            
            let shouldCallJS = (enable == enabledFlag)
            if shouldCallJS {
                let jsScript = "HttpTool.NativeToJs('recharge')"
                let nilCompletion: (() -> Void)? = nil
                viewController?.ko_evaluateJavaScript(jsScript, completion: nilCompletion)
            }
            return
        }
        
        let didMoveToMainKey = "DidMoveToMainPage"
        let isDidMoveToMain = (messageName == didMoveToMainKey)
        
        if isDidMoveToMain {
            guard let vc = viewController else { return }
            let progressValue: CGFloat = 1
            let progressInstances = [vc.ko_progressView].compactMap { $0 }
            progressInstances.forEach { $0.ko_setProgress(progress: progressValue) }
            
            let mainQueue = DispatchQueue.main
            let transitionDelay: Double = 0.1
            let currentTime = DispatchTime.now()
            let delayInterval = DispatchTimeInterval.milliseconds(Int(transitionDelay * 1000))
            let deadline = currentTime + delayInterval
            
            mainQueue.asyncAfter(deadline: deadline) { [weak self] in
                guard let strongSelf = self, let vc = strongSelf.viewController else { return }
                
                let launchViews = [vc.ko_launchView].compactMap { $0 }
                guard !launchViews.isEmpty else { return }
                let launch = launchViews[0]
                
                let hasSuperview = (launch.superview != nil)
                guard hasSuperview else { return }
                
                let webViewOptional = vc.ko_webView
                let webViews = [webViewOptional].compactMap { $0 }
                guard !webViews.isEmpty else { return }
                let webView = webViews[0]
                
                let transitionDuration: Double = 0.1
                var options: UIView.AnimationOptions = []
                options.insert(.transitionCrossDissolve)
                options.insert(.curveEaseInOut)
                
                UIView.transition(
                    from: launch,
                    to: webView,
                    duration: transitionDuration,
                    options: options) { _ in
                    let launchInstance = vc.ko_launchView
                    launchInstance?.removeFromSuperview()
                    
                    let progressInstance = vc.ko_progressView
                    progressInstance?.removeFromSuperview()
                    
                    let nilLaunchView: UIImageView? = nil
                    vc.ko_launchView = nilLaunchView
                    
                    let nilProgressView: KoProgressView? = nil
                    vc.ko_progressView = nilProgressView
                }
            }
            
            let movedFlag = true
            viewController?.ko_didMoveToMain = movedFlag
            
            let jsDelay: Double = 0.2
            let jsDelayInterval = DispatchTimeInterval.milliseconds(Int(jsDelay * 1000))
            let jsDeadline = currentTime + jsDelayInterval
            
            mainQueue.asyncAfter(deadline: jsDeadline) { [weak self] in
                guard let strongSelf = self, let vc = strongSelf.viewController else { return }
                
                let pendingScripts = [vc.ko_jsWhenMoveToMain].compactMap { $0 }
                guard !pendingScripts.isEmpty else { return }
                let js = pendingScripts[0]
                
                let nilScript: String? = nil
                vc.ko_jsWhenMoveToMain = nilScript
                
                let nilCompletion: (() -> Void)? = nil
                vc.ko_evaluateJavaScript(js, completion: nilCompletion)
            }
            return
        }
        
        var scriptHandlers: [String: String] = [:]
        scriptHandlers["newTppClose"] = "newTppClose();"
        scriptHandlers["openVipService"] = "openVipService();"
        scriptHandlers["recharge"] = "recharge();"
        
        let scriptKeys = Array(scriptHandlers.keys)
        let matchingKeys = scriptKeys.filter { $0 == messageName }
        
        if !matchingKeys.isEmpty {
            let key = matchingKeys[0]
            let scriptValue = scriptHandlers[key]
            let scripts = [scriptValue].compactMap { $0 }
            let nilCompletion: (() -> Void)? = nil
            scripts.forEach { viewController?.ko_evaluateJavaScript($0, completion: nilCompletion) }
            return
        }
        
        let logoutKey = "Logout"
        let isLogout = (messageName == logoutKey)
        if isLogout {
            viewController?.ko_switchToLoginScreen()
            return
        }
        
        let openAppBrowserKey = "OpenAppBrowser"
        let isOpenAppBrowser = (messageName == openAppBrowserKey)
        if isOpenAppBrowser {
            let urlStrings = [body].compactMap { $0 as? String }
            let urls = urlStrings.compactMap { URL(string: $0) }
            urls.forEach { viewController?.ko_presentSafariViewController(with: $0) }
            return
        }
        
        let openLinkKey = "OpenLink"
        let isOpenLink = (messageName == openLinkKey)
        if isOpenLink {
            let urlStrings = [body].compactMap { $0 as? String }
            let urls = urlStrings.compactMap { URL(string: $0) }
            urls.forEach { viewController?.ko_openExternalURL($0) }
            return
        }
        
        let logPurchaseKey = "LogPurchase"
        let isLogPurchase = (messageName == logPurchaseKey)
        if isLogPurchase {
            let dictionaries = [body].compactMap { $0 as? [String: Any] }
            guard !dictionaries.isEmpty else { return }
            let dictionary = dictionaries[0]
            guard let viewModel = viewController?.ko_viewModel else { return }
            viewModel.ko_logPurchase(data: dictionary)
            return
        }
        
        let openAppStoreReviewKey = "OpenAppStoreReview"
        let isOpenAppStoreReview = (messageName == openAppStoreReviewKey)
        if isOpenAppStoreReview {
            viewController?.ko_presentAppStoreReview()
            return
        }
        
        let openAppSettingsKey = "OpenAppSettings"
        let isOpenAppSettings = (messageName == openAppSettingsKey)
        if isOpenAppSettings {
            viewController?.ko_presentAppSettings()
            return
        }
        
        let openInternalWebKey = "OpenInternalWeb"
        let isOpenInternalWeb = (messageName == openInternalWebKey)
        if isOpenInternalWeb {
            let dictionaries = [body].compactMap { $0 as? [String: String] }
            dictionaries.forEach { viewController?.ko_navigateToSimpleWeb(data: $0) }
            return
        }
        
        let updateLanguageKey = "UpdateLanguage"
        let isUpdateLanguage = (messageName == updateLanguageKey)
        if isUpdateLanguage {
            let languages = [body].compactMap { $0 as? String }
            guard let container = viewController?.ko_container else { return }
            let languageService = container.ko_languageService
            languages.forEach { languageService.ko_setLanguageCode($0) }
            return
        }
        
        let callNativeActionKey = "CallNativeAction"
        let isCallNativeAction = (messageName == callNativeActionKey)
        if isCallNativeAction {
            let jsonStrings = [body].compactMap { $0 as? String }
            guard !jsonStrings.isEmpty else { return }
            let jsonString = jsonStrings[0]
            
            let encoding = String.Encoding.utf8
            let dataList = [jsonString.data(using: encoding)].compactMap { $0 }
            guard !dataList.isEmpty else { return }
            let data = dataList[0]
            
            let jsonObjects = [try? JSONSerialization.jsonObject(with: data)].compactMap { $0 as? [String: Any] }
            guard !jsonObjects.isEmpty else { return }
            let dict = jsonObjects[0]
            
            let actionKey = "action"
            let actions = [dict[actionKey]].compactMap { $0 as? String }
            guard !actions.isEmpty else { return }
            let action = actions[0]
            
            let paramKey = "param"
            let params = [dict[paramKey]].compactMap { $0 as? [String: Any] }
            guard !params.isEmpty else { return }
            let param = params[0]
            
            ko_handleWebAction(action, param)
            return
        }
    }
    
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
        let actionIdKey = "actionId"
        let actionIds = [param[actionIdKey]].compactMap { $0 as? String }
        guard !actionIds.isEmpty else { return }
        let actionId = actionIds[0]
        
        let saveImageKey = "saveImage"
        let isSaveImage = (action == saveImageKey)
        if isSaveImage {
            let widthKey = "width"
            let widths = [param[widthKey]].compactMap { $0 as? CGFloat }
            guard !widths.isEmpty else { return }
            let width = widths[0]
            
            let qrUrlKey = "qrUrl"
            let qrUrls = [param[qrUrlKey]].compactMap { $0 as? String }
            guard !qrUrls.isEmpty else { return }
            let qrUrl = qrUrls[0]
            
            let textKey = "text"
            let texts = [param[textKey]].compactMap { $0 as? String }
            guard !texts.isEmpty else { return }
            let text = texts[0]
            
            ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
            return
        }
        
        let shareToNotesKey = "shareToNotes"
        let isShareToNotes = (action == shareToNotesKey)
        if isShareToNotes {
            let textKey = "text"
            let texts = [param[textKey]].compactMap { $0 as? String }
            guard !texts.isEmpty else { return }
            let text = texts[0]
            ko_shareToNotes(text: text, actionId: actionId)
            return
        }
        
        let sendLocalNotificationKey = "sendLocalNotification"
        let isSendLocalNotification = (action == sendLocalNotificationKey)
        if isSendLocalNotification {
            let titleKey = "title"
            let titles = [param[titleKey]].compactMap { $0 as? String }
            
            let contentKey = "content"
            let contents = [param[contentKey]].compactMap { $0 as? String }
            
            let payloadKey = "payload"
            let payloads = [param[payloadKey]].compactMap { $0 as? String }
            
            let hasAllParams = (!titles.isEmpty && !contents.isEmpty && !payloads.isEmpty)
            
            if !hasAllParams {
                let errorKey = "error"
                let errorMessage = "Invalid parameters"
                let errorData: [String: Any] = [errorKey: errorMessage]
                let errorCode = 0
                ko_callNativeActionResult(action: action, code: errorCode, actionId: actionId, extraData: errorData)
                return
            }
            
            let title = titles[0]
            let content = contents[0]
            let payload = payloads[0]
            ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
            return
        }
        
        let silenceLoginKey = "silenceLogin"
        let isSilenceLogin = (action == silenceLoginKey)
        if isSilenceLogin {
            ko_handleSilenceLogin(action, param)
            return
        }
        
        let toCLogoutKey = "toCLogout"
        let isToCLogout = (action == toCLogoutKey)
        if isToCLogout {
            let userDefaults = UserDefaults.standard
            let toCKey = "toC"
            let trueValue = true
            userDefaults.set(trueValue, forKey: toCKey)
            
            guard let container = viewController?.ko_container else { return }
            let userRepo = container.ko_userRepository
            userRepo.ko_clearUser()
            return
        }
        
        let isTestFlightInstalledKey = "isTestFlightInstalled"
        let isTestFlightInstalled = (action == isTestFlightInstalledKey)
        if isTestFlightInstalled {
            let testFlightScheme = "itms-beta://"
            let testFlightURLs = [testFlightScheme].compactMap { URL(string: $0) }
            
            let installedFlag = !testFlightURLs.isEmpty
            let installed = installedFlag
            
            if installedFlag {
                let url = testFlightURLs[0]
                let sharedApp = UIApplication.shared
                let canOpen = sharedApp.canOpenURL(url)
                let resultCode = canOpen ? 1 : 0
                let nilExtraData: [String: Any]? = nil
                ko_callNativeActionResult(action: action, code: resultCode, actionId: actionId, extraData: nilExtraData)
            } else {
                let notInstalledCode = 0
                let nilExtraData: [String: Any]? = nil
                ko_callNativeActionResult(action: action, code: notInstalledCode, actionId: actionId, extraData: nilExtraData)
            }
            return
        }
        
        let onPurchaseKey = "onPurchase"
        let isOnPurchase = (action == onPurchaseKey)
        if isOnPurchase {
            let successCode = 1
            let nilExtraData: [String: Any]? = nil
            ko_callNativeActionResult(action: action, code: successCode, actionId: actionId, extraData: nilExtraData)
            return
        }
        
        let onCreateOrderKey = "onCreateOrder"
        let isOnCreateOrder = (action == onCreateOrderKey)
        if isOnCreateOrder {
            guard let container = viewController?.ko_container else { return }
            let analyticsService = container.ko_analyticsService
            analyticsService.ko_ajCreateOrderEvent()
            
            let successCode = 1
            let nilExtraData: [String: Any]? = nil
            ko_callNativeActionResult(action: action, code: successCode, actionId: actionId, extraData: nilExtraData)
            return
        }
    }
    
    /// 显示登录消息
    func ko_showLoginMessage(_ message: String?) {
        guard let vc = viewController else { return }
        let messages = [message].compactMap { $0 }
        guard !messages.isEmpty else { return }
        let msg = messages[0]
        
        let isEmptyMsg = msg.isEmpty
        guard !isEmptyMsg else { return }
        
        let nilTitle: String? = nil
        let alertStyle = UIAlertController.Style.alert
        let alert = UIAlertController(title: nilTitle, message: msg, preferredStyle: alertStyle)
        
        let okText = "OK"
        let localizedOK = okText.ko_localized
        let defaultStyle = UIAlertAction.Style.default
        let nilHandler: ((UIAlertAction) -> Void)? = nil
        let okAction = UIAlertAction(title: localizedOK, style: defaultStyle, handler: nilHandler)
        alert.addAction(okAction)
        
        let animatedFlag = true
        let nilCompletion: (() -> Void)? = nil
        vc.present(alert, animated: animatedFlag, completion: nilCompletion)
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        guard let vc = viewController else { return }
        let viewModel = vc.ko_viewModel
        let loginResult = viewModel.ko_handleLoginResponse(data: data)
        
        let isSuccess = loginResult.success
        let successFlag = true
        let matchesSuccess = (isSuccess == successFlag)
        
        if matchesSuccess {
            let jsScripts = [loginResult.jsScript].compactMap { $0 }
            let nilCompletion: (() -> Void)? = nil
            jsScripts.forEach { script in
                vc.ko_evaluateJavaScript(script, completion: nilCompletion)
            }
            
            let userDefaults = UserDefaults.standard
            let toCKey = "toC"
            userDefaults.removeObject(forKey: toCKey)
            
            let mainQueue = DispatchQueue.main
            let delaySeconds: Double = 2
            let currentTime = DispatchTime.now()
            let delayInterval = DispatchTimeInterval.seconds(Int(delaySeconds))
            let deadline = currentTime + delayInterval
            
            mainQueue.asyncAfter(deadline: deadline) { [weak self] in
                guard let strongSelf = self else { return }
                
                let actionIdKey = "actionId"
                let actionIdValues = [param[actionIdKey]].compactMap { $0 as? String }
                let defaultActionId = ""
                let actionId = actionIdValues.first ?? defaultActionId
                
                let successCode = 1
                let nilExtraData: [String: Any]? = nil
                strongSelf.ko_callNativeActionResult(action: action, code: successCode, actionId: actionId, extraData: nilExtraData)
            }
        } else {
            viewModel.ko_isNetworkAvailable { [weak self] available in
                guard let strongSelf = self else { return }
                
                let isNetworkAvailable = available
                let availableFlag = true
                let hasNetwork = (isNetworkAvailable == availableFlag)
                
                if hasNetwork {
                    let messageValue = loginResult.message
                    let messages = [messageValue].compactMap { $0 }
                    
                    let hasMessage = !messages.isEmpty
                    if hasMessage {
                        let msg = messages[0]
                        let msgLength = msg.count
                        let isNotEmpty = (msgLength > 0)
                        
                        if isNotEmpty {
                            strongSelf.ko_showLoginMessage(msg)
                        } else {
                            let noConnectionText = "No Internet Connection"
                            let localizedText = noConnectionText.ko_localized
                            strongSelf.ko_showLoginMessage(localizedText)
                        }
                    } else {
                        let noConnectionText = "No Internet Connection"
                        let localizedText = noConnectionText.ko_localized
                        strongSelf.ko_showLoginMessage(localizedText)
                    }
                } else {
                    strongSelf.ko_showNetworkAlert()
                }
                
                let mainQueue = DispatchQueue.main
                mainQueue.async {
                    let actionIdKey = "actionId"
                    let actionIdValues = [param[actionIdKey]].compactMap { $0 as? String }
                    let defaultActionId = ""
                    let actionId = actionIdValues.first ?? defaultActionId
                    
                    let failureCode = 0
                    let nilExtraData: [String: Any]? = nil
                    strongSelf.ko_callNativeActionResult(action: action, code: failureCode, actionId: actionId, extraData: nilExtraData)
                }
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        guard let vc = viewController else { return }
        let titleText = "No Network Connection"
        let localizedTitle = titleText.ko_localized
        
        let messageText = "No network connection. Please check your internet settings."
        let localizedMessage = messageText.ko_localized
        
        let alertStyle = UIAlertController.Style.alert
        let alert = UIAlertController(title: localizedTitle, message: localizedMessage, preferredStyle: alertStyle)
        
        let cancelText = "Cancel"
        let localizedCancel = cancelText.ko_localized
        let cancelStyle = UIAlertAction.Style.cancel
        let nilCancelHandler: ((UIAlertAction) -> Void)? = nil
        let cancelAction = UIAlertAction(title: localizedCancel, style: cancelStyle, handler: nilCancelHandler)
        alert.addAction(cancelAction)
        
        let settingsText = "Open Settings"
        let localizedSettings = settingsText.ko_localized
        let defaultStyle = UIAlertAction.Style.default
        
        let settingsHandler: (UIAlertAction) -> Void = { _ in
            let settingsURLString = UIApplication.openSettingsURLString
            let settingsURLs = [settingsURLString].compactMap { URL(string: $0) }
            
            guard !settingsURLs.isEmpty else { return }
            let settingsURL = settingsURLs[0]
            
            let sharedApp = UIApplication.shared
            sharedApp.open(settingsURL)
        }
        
        let settingsAction = UIAlertAction(title: localizedSettings, style: defaultStyle, handler: settingsHandler)
        alert.addAction(settingsAction)
        
        let animatedFlag = true
        let nilCompletion: (() -> Void)? = nil
        vc.present(alert, animated: animatedFlag, completion: nilCompletion)
    }
    
    /// 处理静默登录
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        guard let vc = viewController else { return }
        let container = KoDependencyContainer.default
        let authService = container.ko_authService
        
        let nilInviteCode: String? = nil
        
        let loginCallback: ([String: Any]) -> Void = { [weak self] data in
            guard let strongSelf = self else { return }
            strongSelf.ko_handleLoginResp(data, action: action, param: param)
        }
        
        authService.ko_manualLogin(inviteCode: nilInviteCode, completion: loginCallback)
    }
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        guard let vc = viewController else { return }
        let viewModel = vc.ko_viewModel
        
        let notificationCallback: (Bool, String?) -> Void = { [weak self] success, error in
            guard let strongSelf = self else { return }
            
            let errorValues = [error].compactMap { $0 }
            let hasError = !errorValues.isEmpty
            
            var extraData: [String: Any]?
            if hasError {
                let errorMessage = errorValues[0]
                let errorKey = "error"
                var errorDict: [String: Any] = [:]
                errorDict[errorKey] = errorMessage
                extraData = errorDict
            } else {
                extraData = nil
            }
            
            let actionName = "sendLocalNotification"
            let successFlag = true
            let isSuccess = (success == successFlag)
            let resultCode = isSuccess ? 1 : 0
            
            strongSelf.ko_callNativeActionResult(
                action: actionName,
                code: resultCode,
                actionId: actionId,
                extraData: extraData
            )
        }
        
        viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload, completion: notificationCallback)
    }
    
    /// 获取KeyWindow的根视图控制器
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        if #available(iOS 13.0, *) {
            if let sceneRoot = UIApplication.shared.connectedScenes
                .compactMap({ $0 as? UIWindowScene })
                .flatMap({ $0.windows })
                .first(where: { $0.isKeyWindow })?.rootViewController {
                return sceneRoot
            }
        }
        return UIApplication.shared.keyWindow?.rootViewController
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        guard let vc = viewController else { return }
        let mainQueue = DispatchQueue.main
        
            mainQueue.async { [weak self] in
            guard let strongSelf = self, let strongVC = strongSelf.viewController else { return }
            
            let activityItems = [text]
            let nilApplicationActivities: [UIActivity]? = nil
            let activityVC = UIActivityViewController(activityItems: activityItems, applicationActivities: nilApplicationActivities)
            
            let completionHandler: (UIActivity.ActivityType?, Bool, [Any]?, Error?) -> Void = { [weak self] activityType, completed, items, error in
                guard let strongSelf = self else { return }
                
                let completedFlag = true
                let isCompleted = (completed == completedFlag)
                
                let activityTypeValues = [activityType].compactMap { $0 }
                let hasActivityType = !activityTypeValues.isEmpty
                
                var resultCode = 0
                var extraData: [String: Any]? = nil
                
                if isCompleted && hasActivityType {
                    let type = activityTypeValues[0]
                    let rawValue = type.rawValue
                    let notesExtension = "com.apple.mobilenotes.SharingExtension"
                    let isNotesExtension = (rawValue == notesExtension)
                    
                    if isNotesExtension {
                        resultCode = 1
                    }
                }
                
                let errorValues = [error].compactMap { $0 }
                let hasError = !errorValues.isEmpty
                
                if hasError {
                    let errorInstance = errorValues[0]
                    let errorDescription = errorInstance.localizedDescription
                    let errorKey = "error"
                    var errorDict: [String: Any] = [:]
                    errorDict[errorKey] = errorDescription
                    extraData = errorDict
                }
                
                let actionName = "shareToNotes"
                strongSelf.ko_callNativeActionResult(action: actionName, code: resultCode, actionId: actionId, extraData: extraData)
            }
            
            activityVC.completionWithItemsHandler = completionHandler
            
            let topVCOptional = strongSelf.ko_getKeyWindowRootViewController()
            let topVCs = [topVCOptional].compactMap { $0 }
            
            guard !topVCs.isEmpty else { return }
            let topVC = topVCs[0]
            
            let animatedFlag = true
            let nilCompletion: (() -> Void)? = nil
            topVC.present(activityVC, animated: animatedFlag, completion: nilCompletion)
        }
    }
    
    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        guard let vc = viewController else { return }
        let viewModel = vc.ko_viewModel
        let jsStringOptional = viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData)
        
        let jsStrings = [jsStringOptional].compactMap { $0 }
        guard !jsStrings.isEmpty else { return }
        let jsString = jsStrings[0]
        
        let mainQueue = DispatchQueue.main
        mainQueue.async { [weak self] in
            guard let strongSelf = self, let strongVC = strongSelf.viewController else { return }
            
            let nilCompletion: (() -> Void)? = nil
            strongVC.ko_evaluateJavaScript(jsString, completion: nilCompletion)
        }
    }
    
    /// 生成并保存二维码图片
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        guard let vc = viewController else { return }
        let viewModel = vc.ko_viewModel
        
        let qrCodeCallback: (Bool, String?) -> Void = { [weak self] success, error in
            guard let strongSelf = self else { return }
            
            let errorValues = [error].compactMap { $0 }
            let hasError = !errorValues.isEmpty
            
            var extraData: [String: Any]?
            if hasError {
                let errorMessage = errorValues[0]
                let errorKey = "error"
                var errorDict: [String: Any] = [:]
                errorDict[errorKey] = errorMessage
                extraData = errorDict
            } else {
                extraData = nil
            }
            
            let actionName = "saveImage"
            let successFlag = true
            let isSuccess = (success == successFlag)
            let resultCode = isSuccess ? 1 : 0
            
            strongSelf.ko_callNativeActionResult(
                action: actionName,
                code: resultCode,
                actionId: actionId,
                extraData: extraData
            )
        }
        
        viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, completion: qrCodeCallback)
    }
}
