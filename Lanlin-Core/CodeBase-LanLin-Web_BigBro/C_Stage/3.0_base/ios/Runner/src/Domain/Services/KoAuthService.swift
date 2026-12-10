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
        guard ko_userRepository.ko_isLoggedIn() else {
            completion(["result": false, "msg": ""])
            return
        }
        
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            if success {
                KoRemotePushService.ko_shared.ko_connect()
                self.ko_configService.ko_getStrategy(completion: completion)
            } else {
                completion(["result": false, "msg": ""])
            }
        }
    }
    
    /// 执行手动登录
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            guard success else {
                completion(["result": false, "msg": ""])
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
    }
    
    // MARK: - Private Methods
    
    /// 执行登录请求
    private func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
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
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let token = (loginData["token"] as? String) ?? ""
        let userInfo = loginData["userInfo"] as? [String: Any]
        let userId = (userInfo?["userId"] as? String) ?? ""
        let isFirstRegister = ((loginData["isFirstRegister"] as? Int) ?? 0) == 1
        
        let user = KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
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
