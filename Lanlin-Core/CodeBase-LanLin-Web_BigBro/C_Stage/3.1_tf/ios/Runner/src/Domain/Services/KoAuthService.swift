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
    
    private var ko_loginContext: [String: Any] = [:]
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 执行自动登录
    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let failureResult = ko_buildFailureResult()
        let isLoggedIn = ko_userRepository.ko_isLoggedIn()
        guard isLoggedIn else {
            completion(failureResult)
            return
        }
        ko_executeAutoLoginFlow(completion)
    }
    
    /// 执行自动登录流程
    private func ko_executeAutoLoginFlow(_ completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            switch success {
            case true:
                KoRemotePushService.ko_shared.ko_connect()
                self.ko_configService.ko_getStrategy(completion: completion)
            case false:
                completion(self.ko_buildFailureResult())
            }
        }
    }
    
    /// 构建失败结果
    private func ko_buildFailureResult() -> [String: Any] {
        var result: [String: Any] = [:]
        result["result"] = false
        result["msg"] = ""
        return result
    }
    
    /// 执行手动登录
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_configService.ko_getConfig { [weak self] configSuccess in
            guard let self = self else { return }
            self.ko_processManualLoginConfig(configSuccess, code: inviteCode, completion: completion)
        }
    }
    
    /// 处理手动登录配置结果
    private func ko_processManualLoginConfig(_ success: Bool, code: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        guard success else {
            completion(ko_buildFailureResult())
            return
        }
        ko_performLogin(inviteCode: code, completion: completion)
    }
    
    /// 绑定邀请码
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let code = parameters["code"] ?? ""
        let defaultCode = KoApp.default.ko_defaultInviteCode
        guard code != defaultCode else {
            completion("Bind Failed".ko_localized)
            return
        }
        let bindContext = ko_prepareBindContext(parameters)
        ko_executeBindRequest(bindContext, completion: completion)
    }
    
    /// 准备绑定上下文
    private func ko_prepareBindContext(_ params: [String: String]) -> [String: Any] {
        var context: [String: Any] = [:]
        context["code"] = params["code"] ?? ""
        context["fromA"] = params["source"] == "2"
        context["fillType"] = params["fillType"] ?? "0"
        context["source"] = params["source"] ?? "1"
        if let isFromA = context["fromA"] as? Bool, isFromA {
            SVProgressHUD.show()
        }
        return context
    }
    
    /// 执行绑定请求
    private func ko_executeBindRequest(_ context: [String: Any], completion: @escaping (String) -> Void) {
        var requestParams: [String: Any] = [:]
        requestParams["invitationCode"] = context["code"]
        requestParams["invitationType"] = "5"
        requestParams["fillType"] = context["fillType"]
        requestParams["source"] = context["source"]
        let fromA = context["fromA"] as? Bool ?? false
        ko_networkClient.ko_post(url: KoApp.default.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }
            let bindSuccess = self.ko_evaluateBindResponse(response)
            self.ko_handleBindResult(success: bindSuccess, fromA: fromA, errorMsg: response.ko_msg, completion: completion)
        }
    }
    
    /// 评估绑定响应
    private func ko_evaluateBindResponse(_ response: KoNetworkResponse) -> Bool {
        guard response.ko_isSuccess() else { return false }
        guard let data = response.ko_data as? [String: Any] else { return false }
        guard let isSuccess = data["isSuccess"] as? Bool else { return false }
        return isSuccess
    }
    
    // MARK: - Private Methods
    
    /// 执行登录请求
    private func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let loginConfig = ko_resolveLoginConfig(inviteCode)
        ko_networkClient.ko_post(url: loginConfig["url"] as? String ?? "", parameters: loginConfig["params"] as? [String: Any]) { [weak self] response in
            guard let self = self else { return }
            self.ko_processLoginResponse(response, completion: completion)
        }
    }
    
    /// 解析登录配置
    private func ko_resolveLoginConfig(_ inviteCode: String?) -> [String: Any] {
        var config: [String: Any] = [:]
        let hasValidCode = inviteCode != nil && inviteCode?.isEmpty == false
        if hasValidCode {
            config["url"] = KoApp.default.ko_inviteCodeLogin
            config["params"] = ko_buildInviteCodeParams(inviteCode!)
        } else {
            config["url"] = KoApp.default.ko_oauth
            config["params"] = ko_buildOAuthParams()
        }
        return config
    }
    
    /// 构建邀请码参数
    private func ko_buildInviteCodeParams(_ code: String) -> [String: Any] {
        var params: [String: Any] = [:]
        params["code"] = code
        params["type"] = "2"
        let isCR = code == KoApp.default.ko_defaultInviteCode
        params["isCR"] = isCR ? "true" : "false"
        return params
    }
    
    /// 构建OAuth参数
    private func ko_buildOAuthParams() -> [String: Any] {
        var params: [String: Any] = [:]
        params["token"] = KoApp.default.ko_uuid
        params["oauthType"] = "6"
        params["isCR"] = "true"
        let riskInfo = ko_extractRiskInfo()
        if let info = riskInfo, info.isEmpty == false {
            params["info"] = info
        }
        return params
    }
    
    /// 提取风控信息
    private func ko_extractRiskInfo() -> String? {
        guard let config = KoApp.default.ko_config else { return nil }
        guard let riskConfig = config["riskControlInfoConfig"] as? [String: Any] else { return nil }
        guard let encryptKey = riskConfig["k_factor"] as? String else { return nil }
        let riskParams = ko_networkClient.ko_buildRiskParameters()
        let encrypted = ko_encryption.ko_aes128Encrypt(data: riskParams, key: encryptKey)
        return encrypted.isEmpty ? nil : encrypted
    }
    
    /// 处理登录响应
    private func ko_processLoginResponse(_ response: KoNetworkResponse, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        guard response.ko_isSuccess() else {
            var failResult: [String: Any] = [:]
            failResult["result"] = false
            failResult["msg"] = response.ko_msg
            completion(failResult)
            return
        }
        guard let loginData = response.ko_data as? [String: Any] else {
            var failResult: [String: Any] = [:]
            failResult["result"] = false
            failResult["msg"] = response.ko_msg
            completion(failResult)
            return
        }
        ko_handleLoginSuccess(loginData: loginData, completion: completion)
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let user = ko_extractUserFromLoginData(loginData)
        ko_userRepository.ko_saveUser(user: user)
        KoRemotePushService.ko_shared.ko_connect()
        ko_configService.ko_getStrategy(completion: completion)
    }
    
    /// 从登录数据提取用户
    private func ko_extractUserFromLoginData(_ data: [String: Any]) -> KoUser {
        let token = (data["token"] as? String) ?? ""
        let userInfo = data["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let registerFlag = (data["isFirstRegister"] as? Int) ?? 0
        let isNewUser = registerFlag == 1
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isNewUser)
    }
    
    /// 处理绑定结果
    private func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        ko_configService.ko_getStrategy { [weak self] _ in
            guard let self = self else { return }
            let resultMap = self.ko_buildBindResultMap(success)
            self.ko_dispatchBindAction(fromA: fromA, resultMap: resultMap)
            let message = self.ko_resolveBindMessage(success, errorMsg: errorMsg)
            completion(message)
        }
    }
    
    /// 构建绑定结果映射
    private func ko_buildBindResultMap(_ success: Bool) -> [String: Any] {
        var map: [String: Any] = [:]
        map["strategyData"] = KoApp.default.ko_strategy ?? [:]
        if success == false {
            map["failure"] = "1"
        }
        return map
    }
    
    /// 分发绑定动作
    private func ko_dispatchBindAction(fromA: Bool, resultMap: [String: Any]) {
        let shouldSwitchToWeb = ko_shouldSwitchToWebView()
        switch fromA {
        case true:
            SVProgressHUD.dismiss()
            if shouldSwitchToWeb {
                ko_switchToWebView(bindMap: nil)
            }
        case false:
            ko_handleNonSourceABind(resultMap, shouldSwitch: shouldSwitchToWeb)
        }
    }
    
    /// 处理非来源A的绑定
    private func ko_handleNonSourceABind(_ resultMap: [String: Any], shouldSwitch: Bool) {
        let inWeb = KoApp.default.ko_inWeb
        if inWeb {
            let notificationName = Notification.Name(rawValue: "BindInviteCodeNotification")
            NotificationCenter.default.post(name: notificationName, object: nil, userInfo: resultMap)
        } else if shouldSwitch {
            ko_switchToWebView(bindMap: resultMap)
        }
    }
    
    /// 检查是否应切换到WebView
    private func ko_shouldSwitchToWebView() -> Bool {
        guard let strategy = KoApp.default.ko_strategy else { return false }
        guard let isReviewPkg = strategy["isReviewPkg"] as? Bool else { return false }
        return isReviewPkg == false
    }
    
    /// 解析绑定消息
    private func ko_resolveBindMessage(_ success: Bool, errorMsg: String) -> String {
        guard success == false else { return "" }
        guard errorMsg.isEmpty else { return errorMsg }
        return "Bind Failed".ko_localized
    }
    
    /// 切换到WebView
    private func ko_switchToWebView(bindMap: [String: Any]?) {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        let webVC = ko_createWebViewController(bindMap)
        let navController = KoBaseNavigationController(rootViewController: webVC)
        appDelegate.window?.rootViewController = navController
        appDelegate.window?.makeKeyAndVisible()
    }
    
    /// 创建WebViewController
    private func ko_createWebViewController(_ bindMap: [String: Any]?) -> KoWebViewController {
        let vc = KoWebViewController()
        if let map = bindMap {
            vc.ko_bindMap = map
        }
        return vc
    }
}
