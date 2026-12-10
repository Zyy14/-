//
//  KoConfigService.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 配置服务
public class KoConfigService: NSObject {
    
    // MARK: - Properties
    private lazy var ko_networkClient: KoNetworkClient = {
        return KoDependencyContainer.default.ko_networkClient
    }()
    private lazy var ko_configRepository: KoConfigRepository = {
        return KoDependencyContainer.default.ko_configRepository
    }()
    private lazy var ko_encryption: KoEncryption = {
        return KoDependencyContainer.default.ko_encryption
    }()
    private var ko_isGetConfig: Bool = false
    private var ko_getConfigCompletions: [((_ success: Bool) -> Void)] = []
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 获取应用配置信息
    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        let appInstance = KoApp.default
        let currentEncKey = appInstance.ko_encKey
        let keyLength = currentEncKey.count
        let hasEncKey = keyLength > 0
        
        if hasEncKey {
            let successStatus = true
            completion(successStatus)
            return
        }
        
        let isRequestingConfig = ko_isGetConfig
        if isRequestingConfig {
            var pendingList = ko_getConfigCompletions
            pendingList.append(completion)
            ko_getConfigCompletions = pendingList
            return
        }
        
        let requestingFlag = true
        ko_isGetConfig = requestingFlag
        
        var requestParams = [String: Int]()
        let versionKey = "ver"
        let versionValue = 0
        requestParams[versionKey] = versionValue
        
        let networkService = ko_networkClient
        let configEndpoint = appInstance.ko_getConfig
        
        networkService.ko_post(url: configEndpoint, parameters: requestParams) { [weak self] responseData in
            guard let self = self else { return }
            
            let notRequesting = false
            self.ko_isGetConfig = notRequesting
            
            let isSuccessResponse = responseData.ko_isSuccess()
            
            if isSuccessResponse {
                self.ko_processConfigResponse(response: responseData, completion: completion)
            } else {
                self.ko_notifyConfigFailure(completion: completion)
            }
        }
    }
    
    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let networkService = ko_networkClient
        let appInstance = KoApp.default
        let strategyEndpoint = appInstance.ko_getStrategy
        let requestParams: [String: Any]? = nil
        
        networkService.ko_post(url: strategyEndpoint, parameters: requestParams) { [weak self] responseData in
            guard let self = self else { return }
            
            let isSuccessResponse = responseData.ko_isSuccess()
            var strategyData: [String: Any]?
            var hasValidStrategy = false
            
            if isSuccessResponse {
                let payloadData = responseData.ko_data
                if payloadData != nil {
                    if let extractedStrategy = payloadData as? [String: Any] {
                        strategyData = extractedStrategy
                        hasValidStrategy = true
                    }
                }
            }
            
            if hasValidStrategy {
                let repository = self.ko_configRepository
                let strategyToSave = strategyData!
                repository.ko_saveStrategy(strategy: strategyToSave)
                
                var successResult = [String: Any]()
                let resultKey = "result"
                let resultValue = true
                let msgKey = "msg"
                let msgValue = ""
                successResult[resultKey] = resultValue
                successResult[msgKey] = msgValue
                
                completion(successResult)
            } else {
                var failureResult = [String: Any]()
                let resultKey = "result"
                let resultValue = false
                let msgKey = "msg"
                let errorMessage = responseData.ko_msg
                failureResult[resultKey] = resultValue
                failureResult[msgKey] = errorMessage
                
                completion(failureResult)
            }
        }
    }
    
    // MARK: - Private Methods
    
    /// 处理配置响应
    private func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        let responsePayload = response.ko_data
        var configDict: [String: String]?
        
        if responsePayload != nil {
            if let extractedDict = responsePayload as? [String: String] {
                configDict = extractedDict
            }
        }
        
        if configDict == nil {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        let dataDict = configDict!
        let encryptionService = ko_encryption
        
        let key3Field = "k3"
        var key3Value: String?
        if dataDict.keys.contains(key3Field) {
            let encodedK3 = dataDict[key3Field]
            if encodedK3 != nil {
                key3Value = encryptionService.ko_base64Decode(string: encodedK3)
            }
        }
        
        if key3Value == nil {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        let key2Field = "k2"
        var key2Value: String?
        if dataDict.keys.contains(key2Field) {
            let encodedK2 = dataDict[key2Field]
            if encodedK2 != nil {
                key2Value = encryptionService.ko_base64Decode(string: encodedK2)
            }
        }
        
        if key2Value == nil {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        let key4Field = "k4"
        var key4Value: String?
        if dataDict.keys.contains(key4Field) {
            let encodedK4 = dataDict[key4Field]
            if encodedK4 != nil {
                key4Value = encryptionService.ko_base64Decode(string: encodedK4)
            }
        }
        
        if key4Value == nil {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        let carriageReturn = "\r\n"
        let emptyString = ""
        let cleanedKey4 = key4Value!.replacingOccurrences(of: carriageReturn, with: emptyString)
        
        let decodedK2 = key2Value!
        let decodedK3 = key3Value!
        var combinedKey = decodedK2
        combinedKey.append(decodedK3)
        
        let appInstance = KoApp.default
        appInstance.ko_encKey = combinedKey
        
        let decryptedJson = encryptionService.ko_aesDecryptToJSON(string: cleanedKey4, key: combinedKey)
        
        if decryptedJson == nil {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        let jsonConfig = decryptedJson!
        let repository = ko_configRepository
        
        repository.ko_saveEncConfig(encConfig: dataDict)
        repository.ko_saveConfig(config: jsonConfig)
        repository.ko_parseConfigItems(config: jsonConfig)
        
        ko_notifyConfigSuccess(completion: completion)
    }
    
    /// 通知配置获取成功
    private func ko_notifyConfigSuccess(completion: @escaping ((_ success: Bool) -> Void)) {
        let successStatus = true
        completion(successStatus)
        
        let pendingCallbacks = ko_getConfigCompletions
        let callbackCount = pendingCallbacks.count
        var callbackIndex = 0
        
        while callbackIndex < callbackCount {
            let callbackBlock = pendingCallbacks[callbackIndex]
            let callbackStatus = true
            callbackBlock(callbackStatus)
            callbackIndex = callbackIndex + 1
        }
        
        ko_getConfigCompletions.removeAll()
    }
    
    /// 通知配置获取失败
    private func ko_notifyConfigFailure(completion: @escaping ((_ success: Bool) -> Void)) {
        let failureStatus = false
        completion(failureStatus)
        
        let pendingCallbacks = ko_getConfigCompletions
        let callbackCount = pendingCallbacks.count
        var callbackIndex = 0
        
        while callbackIndex < callbackCount {
            let callbackBlock = pendingCallbacks[callbackIndex]
            let callbackStatus = false
            callbackBlock(callbackStatus)
            callbackIndex = callbackIndex + 1
        }
        
        ko_getConfigCompletions.removeAll()
    }
}
