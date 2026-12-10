//
//  KoAuthService.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import SVProgressHUD

/// 认证服务
public class KoAuthService {
    
    // MARK: - Public Methods
    
    /// 执行自动登录
    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        guard KoDependencyContainer.default.ko_userRepository.ko_isLoggedIn() else {
            completion(ko_authResult(success: false, msg: ""))
            return
        }
        
        KoDependencyContainer.default.ko_configService.ko_getConfig { success in
            if success {
                KoRemotePushService.ko_shared.ko_connect()
                KoDependencyContainer.default.ko_configService.ko_getStrategy(completion: completion)
            } else {
                completion(self.ko_authResult(success: false, msg: ""))
            }
        }
    }
    
    /// 执行手动登录
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        KoDependencyContainer.default.ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            guard success else {
                completion(self.ko_authResult(success: false, msg: ""))
                return
            }
            
            self.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
    }
    
    /// 绑定邀请码
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let code = parameters["code"] ?? ""
        if code == KoApp.default.ko_defaultInviteCode {
            completion("Bind Failed".ko_localized)
            return
        }
        
        let fromA = parameters["source"] == "2"
        if fromA {
            SVProgressHUD.show()
        }
        
        let requestParams = ko_bindRequestParams(parameters: parameters)
        
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_inviteCodeBind, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }
            
            var success = false
            if response.ko_isSuccess(), let data = response.ko_data as? [String: Any], let isSuccess = data["isSuccess"] as? Bool {
                success = isSuccess
            }
            
            self.ko_handleBindResult(success: success, fromA: fromA, errorMsg: response.ko_msg, completion: completion)
        }
    }
    
    // MARK: - Private Methods
    
    /// 构建认证结果字典
    private func ko_authResult(success: Bool, msg: String) -> [String: Any] {
        var map = Dictionary<String, Any>()
        map["result"] = success
        map["msg"] = msg
        return map
    }
    
    /// 构建绑定请求参数字典
    private func ko_bindRequestParams(parameters: [String: String]) -> [String: Any] {
        var requestParams = Dictionary<String, Any>()
        requestParams["invitationCode"] = parameters["code"] ?? ""
        requestParams["invitationType"] = "5"
        requestParams["fillType"] = parameters["fillType"] ?? "0"
        requestParams["source"] = parameters["source"] ?? "1"
        return requestParams
    }
    
    /// 执行登录请求
    private func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let url = ko_loginUrl(inviteCode: inviteCode)
        let parameters = ko_loginParams(inviteCode: inviteCode)
        
        KoDependencyContainer.default.ko_networkClient.ko_post(url: url, parameters: parameters) { [weak self] response in
            guard let self = self else { return }
            
            guard response.ko_isSuccess(), let loginData = response.ko_data as? [String: Any] else {
                completion(self.ko_authResult(success: false, msg: response.ko_msg))
                return
            }
            
            self.ko_handleLoginSuccess(loginData: loginData, completion: completion)
        }
    }
    
    /// 解析登录 URL
    private func ko_loginUrl(inviteCode: String?) -> String {
        if let code = inviteCode, !code.isEmpty {
            return KoApp.default.ko_inviteCodeLogin
        }
        return KoApp.default.ko_oauth
    }
    
    /// 解析登录参数字典
    private func ko_loginParams(inviteCode: String?) -> [String: Any] {
        if let code = inviteCode, !code.isEmpty {
            var parameters = Dictionary<String, Any>()
            parameters["code"] = code
            parameters["type"] = "2"
            let isCR = code == KoApp.default.ko_defaultInviteCode ? "true" : "false"
            parameters["isCR"] = isCR
            return parameters
        }
        var parameters = Dictionary<String, Any>()
        parameters["token"] = KoApp.default.ko_uuid
        parameters["oauthType"] = "6"
        parameters["isCR"] = "true"
        if let map = KoApp.default.ko_config?["riskControlInfoConfig"] as? [String: Any],
           let encryptKey = map["k_factor"] as? String {
            let info = KoDependencyContainer.default.ko_encryption.ko_aes128Encrypt(data: KoDependencyContainer.default.ko_networkClient.ko_buildRiskParameters(), key: encryptKey)
            if !info.isEmpty {
                parameters["info"] = info
            }
        }
        return parameters
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let user = ko_userFromLoginData(loginData: loginData)
        KoDependencyContainer.default.ko_userRepository.ko_saveUser(user: user)
        
        KoRemotePushService.ko_shared.ko_connect()
        
        KoDependencyContainer.default.ko_configService.ko_getStrategy(completion: completion)
    }
    
    /// 从登录响应构建用户对象
    private func ko_userFromLoginData(loginData: [String: Any]) -> KoUser {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        
        let user = KoUser()
        user.ko_userId = userId
        user.ko_token = token
        user.ko_userInfo = userInfo
        user.ko_isNewUser = isFirstRegister
        return user
    }
    
    /// 处理绑定结果
    private func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        KoDependencyContainer.default.ko_configService.ko_getStrategy { [weak self] strategyResult in
            guard let self = self else { return }
            
            let map = self.ko_bindResultMap(success: success)
            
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
    }
    
    /// 构建绑定结果字典
    private func ko_bindResultMap(success: Bool) -> [String: Any] {
        var map = Dictionary<String, Any>()
        let strategy = KoApp.default.ko_strategy
        if strategy != nil {
            map["strategyData"] = strategy!
        } else {
            map["strategyData"] = Dictionary<String, Any>()
        }
        if !success {
            map["failure"] = "1"
        }
        return map
    }
    
    /// 切换到WebView
    private func ko_switchToWebView(bindMap: [String: Any]?) {
        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
            let vc = KoWebViewController()
            if let map = bindMap {
                vc.ko_bindMap = map
            }
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: vc)
            appDelegate.window?.makeKeyAndVisible()
        }
    }
}
