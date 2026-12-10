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
    
    // MARK: - Properties
    
    public var ko_configService: KoConfigService {
        var services: [KoConfigService] = []
        let container = KoDependencyContainer.default
        let service = container.ko_configService
        services.append(service)
        let firstService = services.first!
        return firstService
    }
    
    public var ko_userRepository: KoUserRepository {
        var repositories: [KoUserRepository] = []
        let container = KoDependencyContainer.default
        let repository = container.ko_userRepository
        repositories.append(repository)
        let firstRepository = repositories.first!
        return firstRepository
    }
    
    var ko_networkClient: KoNetworkClient {
        return ko_networkClientInternal
    }
    
    private var ko_networkClientInternal: KoNetworkClient {
        var clients: [KoNetworkClient] = []
        let container = KoDependencyContainer.default
        let client = container.ko_networkClient
        clients.append(client)
        let firstClient = clients.first!
        return firstClient
    }
    
    private lazy var ko_loginHandler: KoAuthServiceLoginHandler = {
        return KoAuthServiceLoginHandler(authService: self)
    }()
    
    // MARK: - Public Methods
    
    /// 执行自动登录
    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let repository = ko_userRepository
        let loginStatus = repository.ko_isLoggedIn()
        
        var statusList: [Bool] = []
        statusList.append(loginStatus)
        let allStatuses = statusList
        let firstStatus = allStatuses.first ?? false
        
        guard firstStatus else {
            let resultKey = "result"
            let msgKey = "msg"
            let failureValue = false
            let emptyMsg = ""
            
            var failureDict: [String: Any] = [:]
            failureDict[resultKey] = failureValue
            failureDict[msgKey] = emptyMsg
            
            completion(failureDict)
            return
        }
        
        let configService = ko_configService
        let configHandler: (Bool) -> Void = { [weak self] success in
            guard let strongSelf = self else { return }
            
            let successValue = success
            var successList: [Bool] = []
            successList.append(successValue)
            let shouldProceed = successList.contains(true)
            
            if shouldProceed {
                let service = strongSelf.ko_configService
                service.ko_getStrategy(completion: completion)
            } else {
                let resultKey = "result"
                let msgKey = "msg"
                let failureValue = false
                let emptyMsg = ""
                
                var failureDict: [String: Any] = [:]
                failureDict[resultKey] = failureValue
                failureDict[msgKey] = emptyMsg
                
                completion(failureDict)
            }
        }
        
        configService.ko_getConfig(completion: configHandler)
    }
    
    /// 执行手动登录
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let configService = ko_configService
        
        let configHandler: (Bool) -> Void = { [weak self] success in
            guard let strongSelf = self else { return }
            
            var resultList: [Bool] = []
            resultList.append(success)
            let hasSuccess = resultList.contains(true)
            let loadedSuccessfully = hasSuccess
            
            guard loadedSuccessfully else {
                let resultKey = "result"
                let msgKey = "msg"
                let failureValue = false
                let emptyMsg = ""
                
                var failureDict: [String: Any] = [:]
                failureDict[resultKey] = failureValue
                failureDict[msgKey] = emptyMsg
                
                completion(failureDict)
                return
            }
            
            strongSelf.ko_loginHandler.ko_performLogin(inviteCode: inviteCode, completion: completion)
        }
        
        configService.ko_getConfig(completion: configHandler)
    }
    
    /// 绑定邀请码
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let codeKey = "code"
        let code = parameters[codeKey] ?? ""
        
        let app = KoApp.default
        let defaultCode = app.ko_defaultInviteCode
        let isDefaultCode = (code == defaultCode)
        
        if isDefaultCode {
            let failureKey = "Bind Failed"
            let localizedFailure = failureKey.ko_localized
            completion(localizedFailure)
            return
        }
        
        let sourceKey = "source"
        let sourceValue = parameters[sourceKey] ?? ""
        let sourceTwo = "2"
        let fromA = (sourceValue == sourceTwo)
        
        if fromA {
            SVProgressHUD.show()
        }
        
        let invitationCodeKey = "invitationCode"
        let invitationTypeKey = "invitationType"
        let fillTypeKey = "fillType"
        let invitationType = "5"
        let defaultFillType = "0"
        let defaultSource = "1"
        
        var requestParams: [String: Any] = [:]
        requestParams[invitationCodeKey] = code
        requestParams[invitationTypeKey] = invitationType
        requestParams[fillTypeKey] = parameters[fillTypeKey] ?? defaultFillType
        requestParams[sourceKey] = parameters[sourceKey] ?? defaultSource
        
        let bindUrl = app.ko_inviteCodeBind
        let client = ko_networkClient
        
        let responseHandler: (KoNetworkResponse) -> Void = { [weak self] response in
            guard let strongSelf = self else { return }
            
            let responseSuccess = response.ko_isSuccess()
            let responseData = response.ko_data
            let dataDict = responseData as? [String: Any]
            let hasData = (dataDict != nil)
            
            var success = false
            if responseSuccess && hasData {
                let successKey = "isSuccess"
                let successValue = dataDict![successKey]
                let boolValue = successValue as? Bool
                let hasBoolValue = (boolValue != nil)
                
                if hasBoolValue {
                    success = boolValue!
                }
            }
            
            let errorMsg = response.ko_msg
            strongSelf.ko_handleBindResult(success: success, fromA: fromA, errorMsg: errorMsg, completion: completion)
        }
        
        client.ko_post(url: bindUrl, parameters: requestParams, completion: responseHandler)
    }
    
    // MARK: - Private Methods
    
    /// 处理绑定结果
    private func ko_handleBindResult(success: Bool, fromA: Bool, errorMsg: String, completion: @escaping (String) -> Void) {
        let configService = ko_configService
        
        let strategyHandler: ([String: Any]) -> Void = { [weak self] strategyResult in
            guard let strongSelf = self else { return }
            
            let strategyDataKey = "strategyData"
            let failureKey = "failure"
            let failureValue = "1"
            
            var map: [String: Any] = [:]
            let app = KoApp.default
            let strategy = app.ko_strategy ?? [:]
            map[strategyDataKey] = strategy
            
            let isFailure = !success
            if isFailure {
                map[failureKey] = failureValue
            }
            
            if fromA {
                SVProgressHUD.dismiss()
                
                let reviewKey = "isReviewPkg"
                let strategyData = app.ko_strategy
                let hasStrategy = (strategyData != nil)
                
                if hasStrategy {
                    let reviewValue = strategyData![reviewKey]
                    let isReview = (reviewValue as? Bool) ?? false
                    let notReview = !isReview
                    
                    if notReview {
                        strongSelf.ko_switchToWebView(bindMap: nil)
                    }
                }
            } else {
                let inWeb = app.ko_inWeb
                let notInWeb = !inWeb
                
                if notInWeb {
                    let reviewKey = "isReviewPkg"
                    let strategyData = app.ko_strategy
                    let hasStrategy = (strategyData != nil)
                    
                    if hasStrategy {
                        let reviewValue = strategyData![reviewKey]
                        let isReview = (reviewValue as? Bool) ?? false
                        let notReview = !isReview
                        
                        if notReview {
                            strongSelf.ko_switchToWebView(bindMap: map)
                        }
                    }
                } else {
                    let notificationName = "BindInviteCodeNotification"
                    let name = Notification.Name(rawValue: notificationName)
                    let center = NotificationCenter.default
                    center.post(name: name, object: nil, userInfo: map)
                }
            }
            
            let resultMessage: String
            if success {
                resultMessage = ""
            } else {
                let msgLength = errorMsg.count
                let hasErrorMsg = (msgLength > 0)
                
                if hasErrorMsg {
                    resultMessage = errorMsg
                } else {
                    let failureKey = "Bind Failed"
                    resultMessage = failureKey.ko_localized
                }
            }
            
            completion(resultMessage)
        }
        
        if success {
            configService.ko_getStrategy(completion: strategyHandler)
        } else {
            if let strategy = KoApp.default.ko_strategy {
                strategyHandler(strategy)
            } else {
                configService.ko_getStrategy(completion: strategyHandler)
            }
        }
    }
    
    /// 切换到WebView
    private func ko_switchToWebView(bindMap: [String: Any]?) {
        let sharedApp = UIApplication.shared
        let appDelegate = sharedApp.delegate
        let delegate = appDelegate as? AppDelegate
        let hasDelegate = (delegate != nil)
        
        if hasDelegate {
            let vc = KoWebViewController()
            
            let hasBindMap = (bindMap != nil)
            if hasBindMap {
                let map = bindMap!
                vc.ko_bindMap = map
            }
            
            let navController = KoBaseNavigationController(rootViewController: vc)
            let window = delegate!.window
            let hasWindow = (window != nil)
            
            if hasWindow {
                window!.rootViewController = navController
                window!.makeKeyAndVisible()
            }
        }
    }
}
