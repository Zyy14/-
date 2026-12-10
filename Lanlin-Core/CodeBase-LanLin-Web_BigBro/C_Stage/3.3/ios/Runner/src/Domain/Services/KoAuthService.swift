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
        let loginCheck: () -> Bool = { [weak self] in
            guard let self = self else { return false }
            return self.ko_userRepository.ko_isLoggedIn()
        }
        guard loginCheck() else {
            completion(ko_buildFailureResult())
            return
        }
        
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            let handler: [String: () -> Void] = [
                "proceed": {
                    KoRemotePushService.ko_shared.ko_connect()
                    self.ko_configService.ko_getStrategy(completion: completion)
                },
                "abort": {
                    completion(self.ko_buildFailureResult())
                }
            ]
            let action = success ? "proceed" : "abort"
            handler[action]?()
        }
    }
    
    /// 执行手动登录
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let wrappedCompletion: (Bool) -> Void = { [weak self] configReady in
            guard let self = self else { return }
            if !configReady {
                completion(self.ko_buildFailureResult())
                return
            }
            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
        ko_configService.ko_getConfig(completion: wrappedCompletion)
    }
    
    /// 绑定邀请码
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let context = ko_prepareBindContext(parameters)
        guard let ctx = context else {
            completion("Bind Failed".ko_localized)
            return
        }
        
        if ctx["fromA"] as? Bool == true {
            SVProgressHUD.show()
        }
        
        let requestParams = ctx["requestParams"] as? [String: Any] ?? [:]
        ko_networkClient.ko_post(url: KoApp.default.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }
            let bindSuccess = self.ko_extractBindSuccess(response)
            let isFromA = ctx["fromA"] as? Bool ?? false
            self.ko_handleBindResult(success: bindSuccess, fromA: isFromA, errorMsg: response.ko_msg, completion: completion)
        }
    }
    
    // MARK: - Private Methods
    
    /// 执行登录请求
    private func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let resolved = ko_resolveLoginEndpoint(inviteCode)
        
        ko_networkClient.ko_post(url: resolved["url"] as? String ?? "", parameters: resolved["params"] as? [String: Any]) { [weak self] response in
            guard let self = self else { return }
            
            guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                var failMap: [String: Any] = [:]
                failMap["result"] = false
                failMap["msg"] = response.ko_msg
                completion(failMap)
                return
            }
            
            self.ko_handleLoginSuccess(loginData: loginData, completion: completion)
        }
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let user = ko_assembleUser(loginData)
        ko_userRepository.ko_saveUser(user: user)
        
        KoRemotePushService.ko_shared.ko_connect()
        ko_configService.ko_getStrategy(completion: completion)
    }
    
    /// 处理绑定结果
    private func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        ko_configService.ko_getStrategy { [weak self] strategyResult in
            guard let self = self else { return }
            
            var map: [String: Any] = [:]
            map["strategyData"] = KoApp.default.ko_strategy ?? [:]
            if !success {
                map["failure"] = "1"
            }
            
            self.ko_dispatchBindNavigation(fromA: fromA, payload: map)
            
            let resultMsg = self.ko_composeBindResultMessage(success: success, errorMsg: errorMsg)
            completion(resultMsg)
        }
    }
    
    /// 切换到WebView
    private func ko_switchToWebView(bindMap: [String: Any]?) {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        let vc = KoWebViewController()
        bindMap.flatMap { m -> Void in vc.ko_bindMap = m }
        let nav = KoBaseNavigationController(rootViewController: vc)
        appDelegate.window?.rootViewController = nav
        appDelegate.window?.makeKeyAndVisible()
    }
    
    // MARK: - Refactored Helpers
    
    /// 构建失败结果字典
    private func ko_buildFailureResult() -> [String: Any] {
        var result: [String: Any] = [:]
        result["result"] = false
        result["msg"] = ""
        return result
    }
    
    /// 准备绑定邀请码的上下文参数
    private func ko_prepareBindContext(_ parameters: [String: String]) -> [String: Any]? {
        let code = parameters["code"] ?? ""
        if code == KoApp.default.ko_defaultInviteCode {
            return nil
        }
        var ctx: [String: Any] = [:]
        ctx["fromA"] = (parameters["source"] == "2")
        var requestParams: [String: Any] = [:]
        requestParams["invitationCode"] = code
        requestParams["invitationType"] = "5"
        requestParams["fillType"] = parameters["fillType"] ?? "0"
        requestParams["source"] = parameters["source"] ?? "1"
        ctx["requestParams"] = requestParams
        return ctx
    }
    
    /// 从绑定响应中提取成功状态
    private func ko_extractBindSuccess(_ response: KoNetworkResponse) -> Bool {
        guard response.ko_isSuccess() else { return false }
        guard let data = response.ko_data as? [String: Any] else { return false }
        return (data["isSuccess"] as? Bool) ?? false
    }
    
    /// 解析登录端点和参数
    private func ko_resolveLoginEndpoint(_ inviteCode: String?) -> [String: Any] {
        var result: [String: Any] = [:]
        if let code = inviteCode, !code.isEmpty {
            result["url"] = KoApp.default.ko_inviteCodeLogin
            var params: [String: Any] = [:]
            params["code"] = code
            params["type"] = "2"
            params["isCR"] = (code == KoApp.default.ko_defaultInviteCode) ? "true" : "false"
            result["params"] = params
        } else {
            result["url"] = KoApp.default.ko_oauth
            var params: [String: Any] = [:]
            params["token"] = KoApp.default.ko_uuid
            params["oauthType"] = "6"
            params["isCR"] = "true"
            ko_appendRiskInfo(&params)
            result["params"] = params
        }
        return result
    }
    
    /// 追加风控加密信息到参数
    private func ko_appendRiskInfo(_ params: inout [String: Any]) {
        guard let map = KoApp.default.ko_config?["riskControlInfoConfig"] as? [String: Any],
              let encryptKey = map["k_factor"] as? String else { return }
        let info = ko_encryption.ko_aes128Encrypt(data: ko_networkClient.ko_buildRiskParameters(), key: encryptKey)
        if !info.isEmpty {
            params["info"] = info
        }
    }
    
    /// 从登录数据组装用户对象
    private func ko_assembleUser(_ loginData: [String: Any]) -> KoUser {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let registerFlag = (loginData["isFirstRegister"] as? Int) ?? 0
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: registerFlag == 1)
    }
    
    /// 根据绑定来源分发导航行为
    private func ko_dispatchBindNavigation(fromA: Bool, payload: [String: Any]) {
        let isReviewPkg = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool
        let shouldNavigate = (isReviewPkg == false)
        
        if fromA {
            SVProgressHUD.dismiss()
            if shouldNavigate {
                ko_switchToWebView(bindMap: nil)
            }
        } else {
            if !KoApp.default.ko_inWeb {
                if shouldNavigate {
                    ko_switchToWebView(bindMap: payload)
                }
            } else {
                NotificationCenter.default.post(name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil, userInfo: payload)
            }
        }
    }
    
    /// 组合绑定结果消息
    private func ko_composeBindResultMessage(success: Bool, errorMsg: String) -> String {
        if success { return "" }
        if errorMsg.isEmpty { return "Bind Failed".ko_localized }
        return errorMsg
    }
}
