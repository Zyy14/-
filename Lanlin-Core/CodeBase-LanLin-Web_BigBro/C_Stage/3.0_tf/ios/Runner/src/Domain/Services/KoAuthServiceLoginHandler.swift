//
//  KoAuthServiceLoginHandler.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// 认证服务登录处理辅助类
class KoAuthServiceLoginHandler {
    weak var authService: KoAuthService?
    
    init(authService: KoAuthService) {
        self.authService = authService
    }
    
    /// 执行登录请求
    func ko_performLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        guard let service = authService else { return }
        
        let hasInviteCode = (inviteCode != nil)
        let codeValue = inviteCode ?? ""
        let codeLength = codeValue.count
        let isCodeEmpty = (codeLength == 0)
        let shouldUseInviteCodeLogin = hasInviteCode && !isCodeEmpty
        
        let url: String
        var parameters: [String: Any] = [:]
        
        if shouldUseInviteCodeLogin {
            let app = KoApp.default
            url = app.ko_inviteCodeLogin
            
            let codeKey = "code"
            let typeKey = "type"
            let isCRKey = "isCR"
            let typeValue = "2"
            
            let defaultCode = app.ko_defaultInviteCode
            let isDefaultCode = (codeValue == defaultCode)
            let trueValue = "true"
            let falseValue = "false"
            let isCRValue = isDefaultCode ? trueValue : falseValue
            
            parameters[codeKey] = codeValue
            parameters[typeKey] = typeValue
            parameters[isCRKey] = isCRValue
        } else {
            let app = KoApp.default
            url = app.ko_oauth
            
            let tokenKey = "token"
            let oauthTypeKey = "oauthType"
            let isCRKey = "isCR"
            let oauthTypeValue = "6"
            let isCRValue = "true"
            let uuidValue = app.ko_uuid
            
            parameters[tokenKey] = uuidValue
            parameters[oauthTypeKey] = oauthTypeValue
            parameters[isCRKey] = isCRValue
            
            let config = app.ko_config
            let hasConfig = (config != nil)
            
            if hasConfig {
                let riskConfigKey = "riskControlInfoConfig"
                let riskConfig = config![riskConfigKey]
                let riskMap = riskConfig as? [String: Any]
                let hasRiskMap = (riskMap != nil)
                
                if hasRiskMap {
                    let factorKey = "k_factor"
                    let encryptKey = riskMap![factorKey]
                    let encryptKeyString = encryptKey as? String
                    let hasEncryptKey = (encryptKeyString != nil)
                    
                    if hasEncryptKey {
                        let client = service.ko_networkClient
                        let riskParams = client.ko_buildRiskParameters()
                        let info = KoEncryption.ko_aes128Encrypt(data: riskParams, key: encryptKeyString!)
                        let infoLength = info.count
                        let hasInfo = (infoLength > 0)
                        
                        if hasInfo {
                            let infoKey = "info"
                            parameters[infoKey] = info
                        }
                    }
                }
            }
        }
        
        let client = service.ko_networkClient
        let responseHandler: (KoNetworkResponse) -> Void = { [weak self] response in
            guard let strongSelf = self, let service = strongSelf.authService else { return }
            
            let isSuccess = response.ko_isSuccess()
            let responseData = response.ko_data
            let loginData = responseData as? [String: Any]
            let hasLoginData = (loginData != nil)
            let canProceed = isSuccess && hasLoginData
            
            guard canProceed else {
                let resultKey = "result"
                let msgKey = "msg"
                let failureValue = false
                let errorMsg = response.ko_msg
                
                var failureDict: [String: Any] = [:]
                failureDict[resultKey] = failureValue
                failureDict[msgKey] = errorMsg
                
                completion(failureDict)
                return
            }
            
            strongSelf.ko_handleLoginSuccess(loginData: loginData!, completion: completion)
        }
        
        client.ko_post(url: url, parameters: parameters, completion: responseHandler)
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(loginData: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        guard let service = authService else { return }
        
        let tokenKey = "token"
        var tokenCandidates: [String] = []
        
        let keys = loginData.keys
        let keysArray = Array(keys)
        var keyIndex = 0
        while keyIndex < keysArray.count {
            let key = keysArray[keyIndex]
            if key == tokenKey {
                let value = loginData[key]
                if let stringValue = value as? String {
                    tokenCandidates.append(stringValue)
                }
            }
            keyIndex = keyIndex + 1
        }
        let token = tokenCandidates.first ?? ""
        
        let userInfoKey = "userInfo"
        let userInfoValue = loginData[userInfoKey]
        let userInfo = userInfoValue as? [String: Any]
        
        let userIdKey = "userId"
        var userIdCandidates: [String] = []
        if let info = userInfo {
            let infoKeys = info.keys
            let infoKeysArray = Array(infoKeys)
            var infoIndex = 0
            while infoIndex < infoKeysArray.count {
                let key = infoKeysArray[infoIndex]
                if key == userIdKey {
                    let value = info[key]
                    if let stringValue = value as? String {
                        userIdCandidates.append(stringValue)
                    }
                }
                infoIndex = infoIndex + 1
            }
        }
        let userId = userIdCandidates.first ?? ""
        
        let registerKey = "isFirstRegister"
        let registerValue = loginData[registerKey]
        let registerInt = (registerValue as? Int) ?? 0
        var registerFlags: [Bool] = []
        let oneValue = 1
        let zeroValue = 0
        registerFlags.append(registerInt == oneValue)
        registerFlags.append(registerInt != zeroValue)
        let isFirstRegister = registerFlags.first ?? false
        
        let user = KoUser()
        user.ko_userId = userId
        user.ko_token = token
        user.ko_userInfo = userInfo
        user.ko_isNewUser = isFirstRegister
        
        let repository = service.ko_userRepository
        repository.ko_saveUser(user: user)
        
        let configService = service.ko_configService
        configService.ko_getStrategy(completion: completion)
    }
}
