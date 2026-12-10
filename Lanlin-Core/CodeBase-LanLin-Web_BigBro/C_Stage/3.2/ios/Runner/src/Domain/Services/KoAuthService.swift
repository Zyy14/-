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
        var authState = 0
        
        let checkLogin: () -> Bool = { [weak self] in
            guard let self = self else { return false }
            let isLoggedIn = self.ko_userRepository.ko_isLoggedIn()
            return isLoggedIn
        }
        
        let isValid = checkLogin()
        if !isValid {
            authState = 1
        }
        
        if authState == 1 {
            var result: [String: Any] = [:]
            result["result"] = false
            result["msg"] = ""
            completion(result)
            return
        }
        
        let processConfig: (@escaping (Bool) -> Void) -> Void = { [weak self] handler in
            guard let self = self else { return }
            self.ko_configService.ko_getConfig(completion: handler)
        }
        
        processConfig { [weak self] success in
            guard let self = self else { return }
            
            var nextState = success ? 2 : 3
            
            while nextState != 0 {
                switch nextState {
                case 2:
                    let pushService = KoRemotePushService.ko_shared
                    pushService.ko_connect()
                    self.ko_configService.ko_getStrategy(completion: completion)
                    nextState = 0
                case 3:
                    var errorResult: [String: Any] = [:]
                    errorResult["result"] = false
                    errorResult["msg"] = ""
                    completion(errorResult)
                    nextState = 0
                default:
                    nextState = 0
                }
            }
        }
    }
    
    /// 执行手动登录
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        var handlers: [(Any?) -> Any?] = []
        
        let configHandler: (Any?) -> Any? = { [weak self] _ in
            guard let self = self else { return nil }
            var result: Bool?
            self.ko_configService.ko_getConfig { flag in
                result = flag
            }
            return result
        }
        
        let loginHandler: (Any?) -> Any? = { [weak self] _ in
            guard let self = self else { return nil }
            return inviteCode
        }
        
        handlers.append(configHandler)
        handlers.append(loginHandler)
        
        ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            var shouldProceed = false
            if success {
                shouldProceed = true
            } else {
                shouldProceed = false
            }
            
            if !shouldProceed {
                var failureData: [String: Any] = [:]
                failureData["result"] = false
                failureData["msg"] = ""
                completion(failureData)
            } else {
                let performLoginClosure: (String?) -> Void = { [weak self] code in
                    guard let self = self else { return }
                    self.ko_performLogin(inviteCode: code, completion: completion)
                }
                performLoginClosure(inviteCode)
            }
        }
    }
    
    /// 绑定邀请码
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        var validationState = 0
        
        let extractCode: () -> String = {
            var codeValue: String
            if let extracted = parameters["code"] {
                codeValue = extracted
            } else {
                codeValue = ""
            }
            return codeValue
        }
        
        let code = extractCode()
        let defaultCode = KoApp.default.ko_defaultInviteCode
        
        var isDefaultCode = false
        if code == defaultCode {
            isDefaultCode = true
        }
        
        if isDefaultCode {
            validationState = 1
        }
        
        if validationState == 1 {
            let errorText = "Bind Failed"
            let localizedError = KoStringUtil.ko_localized(text: errorText)
            completion(localizedError)
            return
        }
        
        var sourceValue: String
        if let src = parameters["source"] {
            sourceValue = src
        } else {
            sourceValue = "1"
        }
        
        var fromA = false
        if sourceValue == "2" {
            fromA = true
        }
        
        if fromA {
            SVProgressHUD.show()
        }
        
        var requestParams: [String: Any] = [:]
        requestParams["invitationCode"] = code
        requestParams["invitationType"] = "5"
        
        var fillTypeValue: String
        if let ft = parameters["fillType"] {
            fillTypeValue = ft
        } else {
            fillTypeValue = "0"
        }
        requestParams["fillType"] = fillTypeValue
        requestParams["source"] = sourceValue
        
        let bindUrl = KoApp.default.ko_inviteCodeBind
        
        ko_networkClient.ko_post(url: bindUrl, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }
            
            var success = false
            var checkState = 0
            
            let isResponseSuccess = response.ko_isSuccess()
            if isResponseSuccess {
                checkState = 1
            }
            
            if checkState == 1 {
                if let data = response.ko_data as? [String: Any] {
                    if let isSuccess = data["isSuccess"] as? Bool {
                        success = isSuccess
                    }
                }
            }
            
            let errorMsg = response.ko_msg
            self.ko_handleBindResult(success: success, fromA: fromA, errorMsg: errorMsg, completion: completion)
        }
    }
    
    // MARK: - Private Methods
    
    /// 执行登录请求
    private func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        var loginMode = 0
        
        var hasCode = false
        if let code = inviteCode {
            if !code.isEmpty {
                hasCode = true
            }
        }
        
        if hasCode {
            loginMode = 1
        } else {
            loginMode = 2
        }
        
        var url: String = ""
        var parameters: [String: Any] = [:]
        
        while loginMode != 0 {
            switch loginMode {
            case 1:
                let codeLoginUrl = KoApp.default.ko_inviteCodeLogin
                url = codeLoginUrl
                
                let code = inviteCode!
                parameters["code"] = code
                parameters["type"] = "2"
                
                let defaultCode = KoApp.default.ko_defaultInviteCode
                var isCRValue: String
                if code == defaultCode {
                    isCRValue = "true"
                } else {
                    isCRValue = "false"
                }
                parameters["isCR"] = isCRValue
                
                loginMode = 0
                
            case 2:
                let oauthUrl = KoApp.default.ko_oauth
                url = oauthUrl
                
                let uuid = KoApp.default.ko_uuid
                parameters["token"] = uuid
                parameters["oauthType"] = "6"
                parameters["isCR"] = "true"
                
                var riskInfo: String = ""
                if let config = KoApp.default.ko_config {
                    if let riskMap = config["riskControlInfoConfig"] as? [String: Any] {
                        if let key = riskMap["k_factor"] as? String {
                            let riskParams = ko_networkClient.ko_buildRiskParameters()
                            let encrypted = ko_encryption.ko_aes128Encrypt(data: riskParams, key: key)
                            riskInfo = encrypted
                        }
                    }
                }
                
                var shouldAddInfo = false
                if !riskInfo.isEmpty {
                    shouldAddInfo = true
                }
                
                if shouldAddInfo {
                    parameters["info"] = riskInfo
                }
                
                loginMode = 0
                
            default:
                loginMode = 0
            }
        }
        
        ko_networkClient.ko_post(url: url, parameters: parameters) { [weak self] response in
            guard let self = self else { return }
            
            var canProceed = false
            let isSuccess = response.ko_isSuccess()
            if isSuccess {
                if let _ = response.ko_data as? [String: Any] {
                    canProceed = true
                }
            }
            
            if !canProceed {
                var failureResult: [String: Any] = [:]
                failureResult["result"] = false
                failureResult["msg"] = response.ko_msg
                completion(failureResult)
                return
            }
            
            let loginData = response.ko_data as! [String: Any]
            self.ko_handleLoginSuccess(loginData: loginData, completion: completion)
        }
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        var processPipeline: [() -> Void] = []
        
        let extractData: () -> (String, String, [String: Any]?, Bool) = {
            var token: String
            if let t = loginData["token"] as? String {
                token = t
            } else {
                token = ""
            }
            
            var userInfo: [String: Any]?
            if let info = loginData["userInfo"] as? [String: Any] {
                userInfo = info
            }
            
            var userId: String
            if let info = userInfo {
                if let id = info["userId"] as? String {
                    userId = id
                } else {
                    userId = ""
                }
            } else {
                userId = ""
            }
            
            var isFirstRegister = false
            if let registerValue = loginData["isFirstRegister"] as? Int {
                if registerValue == 1 {
                    isFirstRegister = true
                }
            }
            
            return (token, userId, userInfo, isFirstRegister)
        }
        
        let dataResult = extractData()
        let token = dataResult.0
        let userId = dataResult.1
        let userInfo = dataResult.2
        let isFirstRegister = dataResult.3
        
        let saveUserStep: () -> Void = { [weak self] in
            guard let self = self else { return }
            let user = KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: isFirstRegister)
            self.ko_userRepository.ko_saveUser(user: user)
        }
        
        let connectPushStep: () -> Void = {
            let pushService = KoRemotePushService.ko_shared
            pushService.ko_connect()
        }
        
        let getStrategyStep: () -> Void = { [weak self] in
            guard let self = self else { return }
            self.ko_configService.ko_getStrategy(completion: completion)
        }
        
        processPipeline.append(saveUserStep)
        processPipeline.append(connectPushStep)
        processPipeline.append(getStrategyStep)
        
        var index = 0
        let count = processPipeline.count
        while index < count {
            let step = processPipeline[index]
            step()
            index += 1
        }
    }
    
    /// 处理绑定结果
    private func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        ko_configService.ko_getStrategy { [weak self] strategyResult in
            guard let self = self else { return }
            
            var map: [String: Any] = [:]
            let strategyData = KoApp.default.ko_strategy ?? [:]
            map["strategyData"] = strategyData
            
            var hasFailure = false
            if !success {
                hasFailure = true
            }
            
            if hasFailure {
                map["failure"] = "1"
            }
            
            var state = 0
            if fromA {
                state = 1
            } else {
                state = 2
            }
            
            while state != 0 {
                switch state {
                case 1:
                    SVProgressHUD.dismiss()
                    
                    var isReviewApp = true
                    if let strategy = KoApp.default.ko_strategy {
                        if let isApp = strategy["isReviewPkg"] as? Bool {
                            isReviewApp = isApp
                        }
                    }
                    
                    var shouldSwitch = false
                    if !isReviewApp {
                        shouldSwitch = true
                    }
                    
                    if shouldSwitch {
                        self.ko_switchToWebView(bindMap: nil)
                    }
                    
                    state = 0
                    
                case 2:
                    let inWeb = KoApp.default.ko_inWeb
                    var nextState = 0
                    
                    if !inWeb {
                        nextState = 3
                    } else {
                        nextState = 4
                    }
                    
                    switch nextState {
                    case 3:
                        var isReviewApp = true
                        if let strategy = KoApp.default.ko_strategy {
                            if let isApp = strategy["isReviewPkg"] as? Bool {
                                isReviewApp = isApp
                            }
                        }
                        
                        var shouldSwitch = false
                        if !isReviewApp {
                            shouldSwitch = true
                        }
                        
                        if shouldSwitch {
                            self.ko_switchToWebView(bindMap: map)
                        }
                        
                    case 4:
                        let notificationName = Notification.Name(rawValue: "BindInviteCodeNotification")
                        let center = NotificationCenter.default
                        center.post(name: notificationName, object: nil, userInfo: map)
                        
                    default:
                        break
                    }
                    
                    state = 0
                    
                default:
                    state = 0
                }
            }
            
            var resultMessage: String
            if success {
                resultMessage = ""
            } else {
                var hasError = false
                if !errorMsg.isEmpty {
                    hasError = true
                }
                
                if hasError {
                    resultMessage = errorMsg
                } else {
                    let failText = "Bind Failed"
                    resultMessage = KoStringUtil.ko_localized(text: failText)
                }
            }
            
            completion(resultMessage)
        }
    }
    
    /// 切换到WebView
    private func ko_switchToWebView(bindMap: [String: Any]?) {
        let sharedApp = UIApplication.shared
        let appDelegateObj = sharedApp.delegate
        
        var canProceed = false
        if let _ = appDelegateObj as? AppDelegate {
            canProceed = true
        }
        
        if !canProceed {
            return
        }
        
        let appDelegate = appDelegateObj as! AppDelegate
        
        let vc = KoWebViewController()
        
        var hasBindMap = false
        if let map = bindMap {
            hasBindMap = true
            vc.ko_bindMap = map
        }
        
        let navigationController = KoBaseNavigationController(rootViewController: vc)
        
        var window: UIWindow?
        window = appDelegate.window
        
        if let win = window {
            win.rootViewController = navigationController
            win.makeKeyAndVisible()
        }
    }
}
