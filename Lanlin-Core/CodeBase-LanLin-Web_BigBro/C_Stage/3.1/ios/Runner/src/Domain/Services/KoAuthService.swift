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
    
    private var ko_pendingCompletion: (([String: Any]) -> Void)?
    private var ko_currentInviteCode: String?
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 执行自动登录
    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        guard ko_userRepository.ko_isLoggedIn() else {
            completion(["result": false, "msg": ""])
            return
        }
        
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            if success {
                self.ko_configService.ko_getStrategy(completion: completion)
            } else {
                completion(["result": false, "msg": ""])
            }
        }
        */
        
        ko_pendingCompletion = completion
        let loginState = ko_validateLoginState()
        
        if loginState {
            ko_executeAutoLoginFlow()
        } else {
            ko_completeWithFailure(msg: "")
        }
    }
    
    /// 执行手动登录
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            guard success else {
                completion(["result": false, "msg": ""])
                return
            }
            
            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
        */
        
        ko_currentInviteCode = inviteCode
        ko_pendingCompletion = completion
        ko_prepareManualLoginEnvironment()
    }
    
    /// 绑定邀请码
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        /* 原实现保留：
        let code = parameters["code"] ?? ""
        if code == KoApp.default.ko_defaultInviteCode {
            completion("Bind Failed".ko_localized)
            return
        }
        
        let fromA = parameters["source"] == "2"
        if fromA {
            SVProgressHUD.show()
        }
        
        let requestParams: [String: Any] = [
            "invitationCode": code,
            "invitationType": "5",
            "fillType": parameters["fillType"] ?? "0",
            "source": parameters["source"] ?? "1"
        ]
        
        ko_networkClient.ko_post(url: KoApp.default.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }
            
            var success = false
            if response.ko_isSuccess(), let data = response.ko_data as? [String: Any], let isSuccess = data["isSuccess"] as? Bool {
                success = isSuccess
            }
            
            self.ko_handleBindResult(success: success, fromA: fromA, errorMsg: response.ko_msg, completion: completion)
        }
        */
        
        let bindConfig = ko_buildBindConfiguration(from: parameters)
        
        guard ko_validateBindCode(bindConfig["code"] as? String ?? "") else {
            completion("Bind Failed".ko_localized)
            return
        }
        
        ko_displayBindProgressIfNeeded(bindConfig)
        ko_executeBindRequest(config: bindConfig, completion: completion)
    }
    
    // MARK: - Private Methods
    
    /// 验证登录状态
    private func ko_validateLoginState() -> Bool {
        return ko_userRepository.ko_isLoggedIn()
    }
    
    /// 执行自动登录流程
    private func ko_executeAutoLoginFlow() {
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            if success {
                KoRemotePushService.ko_shared.ko_connect()
            }
            
            let handler = success ? self.ko_proceedToStrategy : self.ko_abortWithError
            handler()
        }
    }
    
    /// 继续到策略获取
    private func ko_proceedToStrategy() {
        guard let callback = ko_pendingCompletion else { return }
        ko_configService.ko_getStrategy(completion: callback)
        ko_pendingCompletion = nil
    }
    
    /// 中止并返回错误
    private func ko_abortWithError() {
        ko_completeWithFailure(msg: "")
    }
    
    /// 完成并返回失败
    private func ko_completeWithFailure(msg: String) {
        guard let callback = ko_pendingCompletion else { return }
        callback(["result": false, "msg": msg])
        ko_pendingCompletion = nil
    }
    
    /// 准备手动登录环境
    private func ko_prepareManualLoginEnvironment() {
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            if success {
                self.ko_initiateLoginProcess()
            } else {
                self.ko_completeWithFailure(msg: "")
            }
        }
    }
    
    /// 启动登录流程
    private func ko_initiateLoginProcess() {
        let code = ko_currentInviteCode
        guard let callback = ko_pendingCompletion else { return }
        
        ko_performLogin(inviteCode: code, completion: callback)
        ko_currentInviteCode = nil
        ko_pendingCompletion = nil
    }
    
    /// 执行登录请求
    private func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        let url: String
        var parameters: [String: Any]
        
        if let code = inviteCode, !code.isEmpty {
            url = KoApp.default.ko_inviteCodeLogin
            parameters = [
                "code": code,
                "type": "2",
                "isCR": code == KoApp.default.ko_defaultInviteCode ? "true" : "false"
            ]
        } else {
            url = KoApp.default.ko_oauth
            parameters = [
                "token": KoApp.default.ko_uuid,
                "oauthType": "6",
                "isCR": "true"
            ]
            
            if let map = KoApp.default.ko_config?["riskControlInfoConfig"] as? [String: Any],
               let encryptKey = map["k_factor"] as? String {
                let info = ko_encryption.ko_aes128Encrypt(data: ko_networkClient.ko_buildRiskParameters(), key: encryptKey)
                if !info.isEmpty {
                    parameters["info"] = info
                }
            }
        }
        
        ko_networkClient.ko_post(url: url, parameters: parameters) { [weak self] response in
            guard let self = self else { return }
            
            guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": response.ko_msg])
                return
            }
            
            self.ko_handleLoginSuccess(loginData: loginData, completion: completion)
        }
        */
        
        let loginStrategy = ko_determineLoginStrategy(inviteCode)
        let endpoint = ko_selectEndpoint(for: loginStrategy)
        var requestPayload = ko_constructBaseParameters(for: loginStrategy, code: inviteCode)
        
        ko_enrichParametersIfNeeded(params: &requestPayload, strategy: loginStrategy)
        
        ko_sendLoginRequest(endpoint: endpoint, payload: requestPayload, completion: completion)
    }
    
    /// 确定登录策略
    private func ko_determineLoginStrategy(_ code: String?) -> String {
        if let inviteCode = code, !inviteCode.isEmpty {
            return "invite"
        }
        return "oauth"
    }
    
    /// 选择端点
    private func ko_selectEndpoint(for strategy: String) -> String {
        let endpoints = [
            "invite": KoApp.default.ko_inviteCodeLogin,
            "oauth": KoApp.default.ko_oauth
        ]
        return endpoints[strategy] ?? KoApp.default.ko_oauth
    }
    
    /// 构建基础参数
    private func ko_constructBaseParameters(for strategy: String, code: String?) -> [String: Any] {
        if strategy == "invite" {
            return ko_buildInviteParameters(inviteCode: code)
        }
        return ko_buildOAuthParameters()
    }
    
    /// 构建邀请码参数
    private func ko_buildInviteParameters(inviteCode: String?) -> [String: Any] {
        let code = inviteCode ?? ""
        let isDefaultCode = code == KoApp.default.ko_defaultInviteCode
        
        return [
            "code": code,
            "type": "2",
            "isCR": isDefaultCode ? "true" : "false"
        ]
    }
    
    /// 构建OAuth参数
    private func ko_buildOAuthParameters() -> [String: Any] {
        return [
            "token": KoApp.default.ko_uuid,
            "oauthType": "6",
            "isCR": "true"
        ]
    }
    
    /// 丰富参数（如需要）
    private func ko_enrichParametersIfNeeded(params: inout [String: Any], strategy: String) {
        guard strategy == "oauth" else { return }
        
        if let riskInfo = ko_generateRiskControlInfo() {
            params["info"] = riskInfo
        }
    }
    
    /// 生成风控信息
    private func ko_generateRiskControlInfo() -> String? {
        guard let controlConfig = KoApp.default.ko_config?["riskControlInfoConfig"] as? [String: Any],
              let encryptionKey = controlConfig["k_factor"] as? String else {
            return nil
        }
        
        let riskData = ko_networkClient.ko_buildRiskParameters()
        let encryptedInfo = ko_encryption.ko_aes128Encrypt(data: riskData, key: encryptionKey)
        
        return encryptedInfo.isEmpty ? nil : encryptedInfo
    }
    
    /// 发送登录请求
    private func ko_sendLoginRequest(endpoint: String, payload: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_networkClient.ko_post(url: endpoint, parameters: payload) { [weak self] response in
            guard let self = self else { return }
            
            self.ko_processLoginResponse(response, completion: completion)
        }
    }
    
    /// 处理登录响应
    private func ko_processLoginResponse(_ response: KoNetworkResponse, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let isValidResponse = response.ko_isSuccess()
        let responseData = response.ko_data as? [String: Any]
        
        if isValidResponse, let loginData = responseData {
            ko_handleLoginSuccess(loginData: loginData, completion: completion)
        } else {
            completion(["result": false, "msg": response.ko_msg])
        }
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        
        let user = KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
        ko_userRepository.ko_saveUser(user: user)
        
        ko_configService.ko_getStrategy(completion: completion)
        */
        
        let userModel = ko_assembleUserModel(from: loginData)
        ko_persistUserModel(userModel)
        KoRemotePushService.ko_shared.ko_connect()
        ko_configService.ko_getStrategy(completion: completion)
    }
    
    /// 组装用户模型
    private func ko_assembleUserModel(from data: [String: Any]) -> KoUser {
        let tokenValue = data["token"] as? String ?? ""
        let infoDict = data["userInfo"] as? [String: Any]
        let userIdValue = infoDict?["userId"] as? String ?? ""
        let registerFlag = (data["isFirstRegister"] as? Int ?? 0) == 1
        
        return KoUser(userId: userIdValue, token: tokenValue, userInfo: infoDict, isNewUser: registerFlag)
    }
    
    /// 持久化用户模型
    private func ko_persistUserModel(_ user: KoUser) {
        ko_userRepository.ko_saveUser(user: user)
    }
    
    /// 构建绑定配置
    private func ko_buildBindConfiguration(from params: [String: String]) -> [String: Any] {
        let codeValue = params["code"] ?? ""
        let sourceValue = params["source"] ?? "1"
        let fillTypeValue = params["fillType"] ?? "0"
        
        return [
            "code": codeValue,
            "source": sourceValue,
            "fillType": fillTypeValue,
            "fromA": sourceValue == "2"
        ]
    }
    
    /// 验证绑定码
    private func ko_validateBindCode(_ code: String) -> Bool {
        return code != KoApp.default.ko_defaultInviteCode
    }
    
    /// 显示绑定进度（如需要）
    private func ko_displayBindProgressIfNeeded(_ config: [String: Any]) {
        let shouldDisplay = config["fromA"] as? Bool ?? false
        if shouldDisplay {
            SVProgressHUD.show()
        }
    }
    
    /// 执行绑定请求
    private func ko_executeBindRequest(config: [String: Any], completion: @escaping (String) -> Void) {
        let networkParams = ko_transformToNetworkParams(config)
        
        ko_networkClient.ko_post(url: KoApp.default.ko_inviteCodeBind, parameters: networkParams) { [weak self] response in
            guard let self = self else { return }
            
            let bindSuccess = self.ko_extractBindSuccess(from: response)
            let fromAFlag = config["fromA"] as? Bool ?? false
            
            self.ko_handleBindResult(success: bindSuccess, fromA: fromAFlag, errorMsg: response.ko_msg, completion: completion)
        }
    }
    
    /// 转换为网络参数
    private func ko_transformToNetworkParams(_ config: [String: Any]) -> [String: Any] {
        return [
            "invitationCode": config["code"] ?? "",
            "invitationType": "5",
            "fillType": config["fillType"] ?? "0",
            "source": config["source"] ?? "1"
        ]
    }
    
    /// 提取绑定成功标志
    private func ko_extractBindSuccess(from response: KoNetworkResponse) -> Bool {
        guard response.ko_isSuccess(),
              let responseData = response.ko_data as? [String: Any],
              let successFlag = responseData["isSuccess"] as? Bool else {
            return false
        }
        return successFlag
    }
    
    /// 处理绑定结果
    private func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        /* 原实现保留：
        ko_configService.ko_getStrategy { [weak self] strategyResult in
            guard let self = self else { return }
            
            var map: [String: Any] = [:]
            map["strategyData"] = KoApp.default.ko_strategy ?? [:]
            if !success {
                map["failure"] = "1"
            }
            
            if fromA {
                SVProgressHUD.dismiss()
                if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                    self.ko_switchToWebView(bindMap: nil)
                }
            } else {
                if !KoApp.default.ko_inWeb {
                    if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, !isApp {
                        self.ko_switchToWebView(bindMap: map)
                    }
                } else {
                    NotificationCenter.default.post(name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil, userInfo: map)
                }
            }
            
            completion(success ? "" : (errorMsg.isEmpty ? "Bind Failed".ko_localized : errorMsg))
        }
        */
        
        ko_configService.ko_getStrategy { [weak self] strategyResult in
            guard let self = self else { return }
            
            let resultPayload = self.ko_constructResultPayload(success: success)
            self.ko_routeBindResult(fromA: fromA, payload: resultPayload)
            
            let errorMessage = self.ko_formatBindErrorMessage(success: success, error: errorMsg)
            completion(errorMessage)
        }
    }
    
    /// 构建结果负载
    private func ko_constructResultPayload(success: Bool) -> [String: Any] {
        var payload: [String: Any] = [:]
        payload["strategyData"] = KoApp.default.ko_strategy ?? [:]
        
        if !success {
            payload["failure"] = "1"
        }
        
        return payload
    }
    
    /// 路由绑定结果
    private func ko_routeBindResult(fromA: Bool, payload: [String: Any]) {
        if fromA {
            ko_handleFromARoute()
        } else {
            ko_handleNormalRoute(payload: payload)
        }
    }
    
    /// 处理来自A的路由
    private func ko_handleFromARoute() {
        SVProgressHUD.dismiss()
        
        let shouldSwitchToWeb = ko_shouldTransitionToWeb()
        if shouldSwitchToWeb {
            ko_switchToWebView(bindMap: nil)
        }
    }
    
    /// 处理正常路由
    private func ko_handleNormalRoute(payload: [String: Any]) {
        let isInWebEnvironment = KoApp.default.ko_inWeb
        
        if isInWebEnvironment {
            ko_notifyWebEnvironment(payload: payload)
        } else {
            ko_handleNativeEnvironment(payload: payload)
        }
    }
    
    /// 通知Web环境
    private func ko_notifyWebEnvironment(payload: [String: Any]) {
        NotificationCenter.default.post(name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil, userInfo: payload)
    }
    
    /// 处理原生环境
    private func ko_handleNativeEnvironment(payload: [String: Any]) {
        let shouldTransition = ko_shouldTransitionToWeb()
        if shouldTransition {
            ko_switchToWebView(bindMap: payload)
        }
    }
    
    /// 是否应该转换到Web
    private func ko_shouldTransitionToWeb() -> Bool {
        guard let strategyData = KoApp.default.ko_strategy,
              let isReviewPackage = strategyData["isReviewPkg"] as? Bool else {
            return false
        }
        return !isReviewPackage
    }
    
    /// 格式化绑定错误消息
    private func ko_formatBindErrorMessage(success: Bool, error: String) -> String {
        if success {
            return ""
        }
        
        if error.isEmpty {
            return "Bind Failed".ko_localized
        }
        
        return error
    }
    
    /// 切换到WebView
    private func ko_switchToWebView(bindMap: [String: Any]?) {
        /* 原实现保留：
        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
            let vc = KoWebViewController()
            if let map = bindMap {
                vc.ko_bindMap = map
            }
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: vc)
            appDelegate.window?.makeKeyAndVisible()
        }
        */
        
        guard let delegate = UIApplication.shared.delegate as? AppDelegate,
              let window = delegate.window else {
            return
        }
        
        let webController = ko_prepareWebViewController(bindMap)
        let navigationController = KoBaseNavigationController(rootViewController: webController)
        
        window.rootViewController = navigationController
        window.makeKeyAndVisible()
    }
    
    /// 准备Web视图控制器
    private func ko_prepareWebViewController(_ bindData: [String: Any]?) -> KoWebViewController {
        let controller = KoWebViewController()
        
        if let data = bindData {
            controller.ko_bindMap = data
        }
        
        return controller
    }
}
