//
//  KoAuthService.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import SVProgressHUD

/// 认证服务
public class KoAuthService: NSObject {
    
    // MARK: - Properties
    private lazy var ko_networkClient: KoNetworkClient = {
        return KoDependencyContainer.default.ko_networkClient
    }()
    private lazy var ko_configService: KoConfigService = {
        return KoDependencyContainer.default.ko_configService
    }()
    private lazy var ko_userRepository: KoUserRepository = {
        return KoDependencyContainer.default.ko_userRepository
    }()
    private lazy var ko_encryption: KoEncryption = {
        return KoDependencyContainer.default.ko_encryption
    }()
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 执行自动登录
    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let loginStatus = ko_checkLoginStatus()
        if !loginStatus {
            let failureResult = ko_buildFailureResult()
            completion(failureResult)
            return
        }
        
        ko_fetchConfigAndProceed(completion: completion)
    }
    
    /// Check login status
    private func ko_checkLoginStatus() -> Bool {
        let isLoggedIn = ko_userRepository.ko_isLoggedIn()
        return isLoggedIn
    }
    
    /// Build failure result
    private func ko_buildFailureResult() -> [String: Any] {
        var resultMap: [String: Any] = [:]
        resultMap["result"] = false
        resultMap["msg"] = ""
        return resultMap
    }
    
    /// Fetch config and proceed
    private func ko_fetchConfigAndProceed(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            if success {
                self.ko_configService.ko_getStrategy(completion: completion)
            } else {
                let failureResult = self.ko_buildFailureResult()
                completion(failureResult)
            }
        }
    }
    
    /// 执行手动登录
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            let configStatus = success
            if !configStatus {
                let failureResult = self.ko_buildFailureResult()
                completion(failureResult)
                return
            }
            
            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
    }
    
    /// 绑定邀请码
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let extractedCode = parameters["code"] ?? ""
        let validationResult = ko_validateInviteCode(code: extractedCode)
        
        if !validationResult {
            let failureMessage = "Bind Failed".ko_localized
            completion(failureMessage)
            return
        }
        
        let sourceValue = parameters["source"] ?? ""
        let isFromA = (sourceValue == "2")
        ko_showProgressIfNeeded(fromA: isFromA)
        
        let requestPayload = ko_buildBindRequestPayload(params: parameters, code: extractedCode)
        ko_executeBindRequest(payload: requestPayload, isFromA: isFromA, completion: completion)
    }
    
    /// Validate invite code
    private func ko_validateInviteCode(code: String) -> Bool {
        let defaultCode = KoApp.default.ko_defaultInviteCode
        let isValid = (code != defaultCode)
        return isValid
    }
    
    /// Show progress if needed
    private func ko_showProgressIfNeeded(fromA: Bool) {
        if fromA {
            SVProgressHUD.show()
        }
    }
    
    /// Build bind request payload
    private func ko_buildBindRequestPayload(params: [String: String], code: String) -> [String: Any] {
        var payload: [String: Any] = [:]
        payload["invitationCode"] = code
        payload["invitationType"] = "5"
        payload["fillType"] = params["fillType"] ?? "0"
        payload["source"] = params["source"] ?? "1"
        return payload
    }
    
    /// Execute bind request
    private func ko_executeBindRequest(payload: [String: Any], isFromA: Bool, completion: @escaping (String) -> Void) {
        let targetURL = KoApp.default.ko_inviteCodeBind
        ko_networkClient.ko_post(url: targetURL, parameters: payload) { [weak self] response in
            guard let self = self else { return }
            
            let bindSuccess = self.ko_extractBindSuccess(from: response)
            let errorMessage = response.ko_msg
            
            self.ko_handleBindResult(success: bindSuccess, fromA: isFromA, errorMsg: errorMessage, completion: completion)
        }
    }
    
    /// Extract bind success from response
    private func ko_extractBindSuccess(from response: KoNetworkResponse) -> Bool {
        let isResponseSuccess = response.ko_isSuccess()
        if !isResponseSuccess {
            return false
        }
        
        let responseData = response.ko_data as? [String: Any]
        if responseData == nil {
            return false
        }
        
        let isSuccess = responseData!["isSuccess"] as? Bool
        return isSuccess ?? false
    }
    
    // MARK: - Private Methods
    
    /// 执行登录请求
    private func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let loginContext = ko_determineLoginContext(code: inviteCode)
        let requestConfig = ko_buildLoginRequestConfig(context: loginContext)
        ko_sendLoginRequest(config: requestConfig, completion: completion)
    }
    
    /// Determine login context
    private func ko_determineLoginContext(code: String?) -> (strategy: String, code: String) {
        if code != nil {
            let inviteCode = code!
            if !inviteCode.isEmpty {
                return (strategy: "invite", code: inviteCode)
            }
        }
        return (strategy: "oauth", code: "")
    }
    
    /// Build login request config
    private func ko_buildLoginRequestConfig(context: (strategy: String, code: String)) -> (url: String, params: [String: Any]) {
        if context.strategy == "invite" {
            return ko_buildInviteCodeLoginConfig(code: context.code)
        } else {
            return ko_buildOAuthLoginConfig()
        }
    }
    
    /// Build invite code login config
    private func ko_buildInviteCodeLoginConfig(code: String) -> (url: String, params: [String: Any]) {
        let targetURL = KoApp.default.ko_inviteCodeLogin
        var paramMap: [String: Any] = [:]
        paramMap["code"] = code
        paramMap["type"] = "2"
        
        let defaultCode = KoApp.default.ko_defaultInviteCode
        let isCRValue = (code == defaultCode) ? "true" : "false"
        paramMap["isCR"] = isCRValue
        
        return (url: targetURL, params: paramMap)
    }
    
    /// Build OAuth login config
    private func ko_buildOAuthLoginConfig() -> (url: String, params: [String: Any]) {
        let targetURL = KoApp.default.ko_oauth
        var paramMap: [String: Any] = [:]
        paramMap["token"] = KoApp.default.ko_uuid
        paramMap["oauthType"] = "6"
        paramMap["isCR"] = "true"
        
        let riskInfo = ko_extractRiskInfo()
        if riskInfo != nil {
            paramMap["info"] = riskInfo!
        }
        
        return (url: targetURL, params: paramMap)
    }
    
    /// Extract risk info
    private func ko_extractRiskInfo() -> String? {
        let configData = KoApp.default.ko_config
        if configData == nil {
            return nil
        }
        
        let riskConfig = configData!["riskControlInfoConfig"] as? [String: Any]
        if riskConfig == nil {
            return nil
        }
        
        let encryptKey = riskConfig!["k_factor"] as? String
        if encryptKey == nil {
            return nil
        }
        
        let riskParams = ko_networkClient.ko_buildRiskParameters()
        let encryptedInfo = ko_encryption.ko_aes128Encrypt(data: riskParams, key: encryptKey!)
        
        if encryptedInfo.isEmpty {
            return nil
        }
        
        return encryptedInfo
    }
    
    /// Send login request
    private func ko_sendLoginRequest(config: (url: String, params: [String: Any]), completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_networkClient.ko_post(url: config.url, parameters: config.params) { [weak self] response in
            guard let self = self else { return }
            
            let validationResult = self.ko_validateLoginResponse(response: response)
            if !validationResult.isValid {
                let failureData = self.ko_buildLoginFailureData(errorMsg: response.ko_msg)
                completion(failureData)
                return
            }
            
            self.ko_handleLoginSuccess(loginData: validationResult.data, completion: completion)
        }
    }
    
    /// Validate login response
    private func ko_validateLoginResponse(response: KoNetworkResponse) -> (isValid: Bool, data: [String: Any]) {
        let isSuccess = response.ko_isSuccess()
        if !isSuccess {
            return (isValid: false, data: [:])
        }
        
        let loginData = response.ko_data as? [String: Any]
        if loginData == nil {
            return (isValid: false, data: [:])
        }
        
        return (isValid: true, data: loginData!)
    }
    
    /// Build login failure data
    private func ko_buildLoginFailureData(errorMsg: String) -> [String: Any] {
        var failureMap: [String: Any] = [:]
        failureMap["result"] = false
        failureMap["msg"] = errorMsg
        return failureMap
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let userComponents = ko_extractUserComponents(from: loginData)
        let userObject = ko_constructUserObject(components: userComponents)
        ko_userRepository.ko_saveUser(user: userObject)
        
        ko_configService.ko_getStrategy(completion: completion)
    }
    
    /// Extract user components from login data
    private func ko_extractUserComponents(from data: [String: Any]) -> (token: String, userInfo: [String: Any]?, userId: String, isNew: Bool) {
        let tokenValue = data["token"] as? String
        let token = tokenValue ?? ""
        
        let userInfo = data["userInfo"] as? [String: Any]
        
        let userIdValue = userInfo?["userId"] as? String
        let userId = userIdValue ?? ""
        
        let registerFlag = data["isFirstRegister"] as? Int
        let registerValue = registerFlag ?? 0
        let isNewUser = (registerValue == 1)
        
        return (token: token, userInfo: userInfo, userId: userId, isNew: isNewUser)
    }
    
    /// Construct user object
    private func ko_constructUserObject(components: (token: String, userInfo: [String: Any]?, userId: String, isNew: Bool)) -> KoUser {
        let user = KoUser(userId: components.userId, token: components.token, userInfo: components.userInfo, isNewUser: components.isNew)
        return user
    }
    
    /// 处理绑定结果
    private func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        ko_configService.ko_getStrategy { [weak self] strategyResult in
            guard let self = self else { return }
            
            let resultMap = self.ko_buildBindResultMap(success: success)
            self.ko_processBindUIFlow(isFromA: fromA, resultMap: resultMap)
            
            let completionMessage = self.ko_buildCompletionMessage(success: success, errorMsg: errorMsg)
            completion(completionMessage)
        }
    }
    
    /// Build bind result map
    private func ko_buildBindResultMap(success: Bool) -> [String: Any] {
        var resultMap: [String: Any] = [:]
        let strategyData = KoApp.default.ko_strategy ?? [:]
        resultMap["strategyData"] = strategyData
        
        if !success {
            resultMap["failure"] = "1"
        }
        
        return resultMap
    }
    
    /// Process bind UI flow
    private func ko_processBindUIFlow(isFromA: Bool, resultMap: [String: Any]) {
        if isFromA {
            ko_handleFromAFlow()
        } else {
            ko_handleNormalFlow(resultMap: resultMap)
        }
    }
    
    /// Handle from A flow
    private func ko_handleFromAFlow() {
        SVProgressHUD.dismiss()
        
        let shouldSwitchToWeb = ko_checkIfShouldSwitchToWeb()
        if shouldSwitchToWeb {
            ko_switchToWebView(bindMap: nil)
        }
    }
    
    /// Handle normal flow
    private func ko_handleNormalFlow(resultMap: [String: Any]) {
        let inWebStatus = KoApp.default.ko_inWeb
        
        if !inWebStatus {
            let shouldSwitchToWeb = ko_checkIfShouldSwitchToWeb()
            if shouldSwitchToWeb {
                ko_switchToWebView(bindMap: resultMap)
            }
        } else {
            ko_postBindNotification(userInfo: resultMap)
        }
    }
    
    /// Check if should switch to web
    private func ko_checkIfShouldSwitchToWeb() -> Bool {
        let strategyData = KoApp.default.ko_strategy
        if strategyData == nil {
            return false
        }
        
        let isReviewPkg = strategyData!["isReviewPkg"] as? Bool
        if isReviewPkg == nil {
            return false
        }
        
        return !isReviewPkg!
    }
    
    /// Post bind notification
    private func ko_postBindNotification(userInfo: [String: Any]) {
        let notificationName = Notification.Name(rawValue: "BindInviteCodeNotification")
        NotificationCenter.default.post(name: notificationName, object: nil, userInfo: userInfo)
    }
    
    /// Build completion message
    private func ko_buildCompletionMessage(success: Bool, errorMsg: String) -> String {
        if success {
            return ""
        }
        
        if errorMsg.isEmpty {
            return "Bind Failed".ko_localized
        }
        
        return errorMsg
    }
    
    /// 切换到WebView
    private func ko_switchToWebView(bindMap: [String: Any]?) {
        let appDelegate = ko_getAppDelegate()
        if appDelegate == nil {
            return
        }
        
        let webViewController = ko_createWebViewController(bindMap: bindMap)
        ko_setRootViewController(delegate: appDelegate!, viewController: webViewController)
    }
    
    /// Get app delegate
    private func ko_getAppDelegate() -> AppDelegate? {
        let sharedApp = UIApplication.shared
        let delegate = sharedApp.delegate as? AppDelegate
        return delegate
    }
    
    /// Create web view controller
    private func ko_createWebViewController(bindMap: [String: Any]?) -> KoWebViewController {
        let webVC = KoWebViewController()
        
        if bindMap != nil {
            webVC.ko_bindMap = bindMap!
        }
        
        return webVC
    }
    
    /// Set root view controller
    private func ko_setRootViewController(delegate: AppDelegate, viewController: KoWebViewController) {
        let navigationController = KoBaseNavigationController(rootViewController: viewController)
        delegate.window?.rootViewController = navigationController
        delegate.window?.makeKeyAndVisible()
    }
}
