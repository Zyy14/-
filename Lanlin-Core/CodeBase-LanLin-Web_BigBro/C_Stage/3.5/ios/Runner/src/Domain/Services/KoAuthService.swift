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
        
        
        let loginState = ko_userRepository.ko_isLoggedIn()
        let failureResult: [String: Any] = ["result": false, "msg": ""]
        
        let configHandler: (Bool) -> Void = { [weak self] configSuccess in
            guard let self = self else { return }
            self.ko_processAutoLoginConfig(success: configSuccess, completion: completion)
        }
        
        switch loginState {
        case true:
            ko_configService.ko_getConfig(completion: configHandler)
        case false:
            completion(failureResult)
        }
    }
    
    /// 处理自动登录配置结果
    private func ko_processAutoLoginConfig(success: Bool, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let actions: [String: () -> Void] = [
            "connect": { KoRemotePushService.ko_shared.ko_connect() },
            "strategy": { [weak self] in self?.ko_configService.ko_getStrategy(completion: completion) }
        ]
        
        guard success else {
            completion(["result": false, "msg": ""])
            return
        }
        
        actions["connect"]?()
        actions["strategy"]?()
    }
    
    /// 执行手动登录
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        
        let loginPipeline: (@escaping (Bool) -> Void) -> Void = { [weak self] handler in
            self?.ko_configService.ko_getConfig(completion: handler)
        }
        
        loginPipeline { [weak self] configResult in
            guard let self = self else { return }
            
            let shouldProceed = configResult
            let failureData: [String: Any] = ["result": false, "msg": ""]
            
            if !shouldProceed {
                completion(failureData)
                return
            }
            
            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
    }
    
    /// 绑定邀请码
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        
        
        var bindContext: [String: Any] = [:]
        bindContext["code"] = parameters["code"] ?? ""
        bindContext["fromA"] = parameters["source"] == "2"
        bindContext["fillType"] = parameters["fillType"] ?? "0"
        bindContext["source"] = parameters["source"] ?? "1"
        
        let codeValue = bindContext["code"] as? String ?? ""
        guard codeValue != KoApp.default.ko_defaultInviteCode else {
            completion("Bind Failed".ko_localized)
            return
        }
        
        let isFromA = (bindContext["fromA"] as? Bool) ?? false
        if isFromA {
            SVProgressHUD.show()
        }
        
        var requestParams: [String: Any] = [:]
        requestParams["invitationCode"] = bindContext["code"]
        requestParams["invitationType"] = "5"
        requestParams["fillType"] = bindContext["fillType"]
        requestParams["source"] = bindContext["source"]
        
        ko_networkClient.ko_post(url: KoApp.default.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }
            
            var bindSuccess = false
            let responseValid = response.ko_isSuccess()
            if responseValid {
                if let data = response.ko_data as? [String: Any] {
                    bindSuccess = (data["isSuccess"] as? Bool) ?? false
                }
            }
            
            self.ko_handleBindResult(success: bindSuccess, fromA: isFromA, errorMsg: response.ko_msg, completion: completion)
        }
    }
    
    // MARK: - Private Methods
    
    /// 执行登录请求
    private func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        
        let loginConfig = ko_resolveLoginConfig(inviteCode: inviteCode)
        let targetUrl = loginConfig["url"] as? String ?? ""
        var requestParams = loginConfig["params"] as? [String: Any] ?? [:]
        
        let hasInviteCode = inviteCode != nil && !(inviteCode?.isEmpty ?? true)
        if !hasInviteCode {
            ko_appendRiskInfoIfNeeded(params: &requestParams)
        }
        
        ko_networkClient.ko_post(url: targetUrl, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }
            
            let isValid = response.ko_isSuccess()
            let loginData = response.ko_data as? [String: Any]
            
            guard isValid, let data = loginData else {
                let failResult: [String: Any] = ["result": false, "msg": response.ko_msg]
                completion(failResult)
                return
            }
            
            self.ko_handleLoginSuccess(loginData: data, completion: completion)
        }
    }
    
    /// 解析登录配置
    private func ko_resolveLoginConfig(inviteCode: String?) -> [String: Any] {
        var config: [String: Any] = [:]
        let codeExists = inviteCode != nil && !(inviteCode?.isEmpty ?? true)
        
        if codeExists {
            let code = inviteCode!
            config["url"] = KoApp.default.ko_inviteCodeLogin
            var params: [String: Any] = [:]
            params["code"] = code
            params["type"] = "2"
            params["isCR"] = code == KoApp.default.ko_defaultInviteCode ? "true" : "false"
            config["params"] = params
        } else {
            config["url"] = KoApp.default.ko_oauth
            var params: [String: Any] = [:]
            params["token"] = KoApp.default.ko_uuid
            params["oauthType"] = "6"
            params["isCR"] = "true"
            config["params"] = params
        }
        
        return config
    }
    
    /// 追加风控信息
    private func ko_appendRiskInfoIfNeeded(params: inout [String: Any]) {
        guard let configMap = KoApp.default.ko_config?["riskControlInfoConfig"] as? [String: Any] else { return }
        guard let encryptKey = configMap["k_factor"] as? String else { return }
        
        let riskData = ko_networkClient.ko_buildRiskParameters()
        let encryptedInfo = ko_encryption.ko_aes128Encrypt(data: riskData, key: encryptKey)
        
        guard !encryptedInfo.isEmpty else { return }
        params["info"] = encryptedInfo
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        
        let userModel = ko_buildUserModel(loginData: loginData)
        ko_userRepository.ko_saveUser(user: userModel)
        
        let postLoginActions: [() -> Void] = [
            { KoRemotePushService.ko_shared.ko_connect() },
            { [weak self] in self?.ko_configService.ko_getStrategy(completion: completion) }
        ]
        
        postLoginActions.forEach { action in action() }
    }
    
    /// 构建用户模型
    private func ko_buildUserModel(loginData: [String: Any]) -> KoUser {
        let tokenValue = (loginData["token"] as? String) ?? ""
        let userInfoDict = loginData["userInfo"] as? [String: Any]
        let userIdValue = (userInfoDict?["userId"] as? String) ?? ""
        let registerFlag = (loginData["isFirstRegister"] as? Int) ?? 0
        let isNewUser = registerFlag == 1
        
        return KoUser(userId: userIdValue, token: tokenValue, userInfo: userInfoDict, isNewUser: isNewUser)
    }
    
    /// 处理绑定结果
    private func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        
        
        ko_configService.ko_getStrategy { [weak self] strategyResult in
            guard let self = self else { return }
            
            var bindResultMap: [String: Any] = [:]
            bindResultMap["strategyData"] = KoApp.default.ko_strategy ?? [:]
            if !success {
                bindResultMap["failure"] = "1"
            }
            
            self.ko_dispatchBindResultAction(fromA: fromA, resultMap: bindResultMap)
            
            var completionMessage = ""
            if !success {
                completionMessage = errorMsg.isEmpty ? "Bind Failed".ko_localized : errorMsg
            }
            completion(completionMessage)
        }
    }
    
    /// 分发绑定结果动作
    private func ko_dispatchBindResultAction(fromA: Bool, resultMap: [String: Any]) {
        let isReviewPackage = (KoApp.default.ko_strategy?["isReviewPkg"] as? Bool) ?? true
        let shouldSwitchToWeb = !isReviewPackage
        
        switch fromA {
        case true:
            SVProgressHUD.dismiss()
            if shouldSwitchToWeb {
                ko_switchToWebView(bindMap: nil)
            }
        case false:
            let isCurrentlyInWeb = KoApp.default.ko_inWeb
            
            if !isCurrentlyInWeb {
                if shouldSwitchToWeb {
                    ko_switchToWebView(bindMap: resultMap)
                }
            } else {
                let notificationPayload = resultMap
                NotificationCenter.default.post(name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil, userInfo: notificationPayload)
            }
        }
    }
    
    /// 切换到WebView
    private func ko_switchToWebView(bindMap: [String: Any]?) {
        
        
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        
        let webController = KoWebViewController()
        
        let mapExists = bindMap != nil
        if mapExists {
            webController.ko_bindMap = bindMap!
        }
        
        let navController = KoBaseNavigationController(rootViewController: webController)
        appDelegate.window?.rootViewController = navController
        appDelegate.window?.makeKeyAndVisible()
    }
}
