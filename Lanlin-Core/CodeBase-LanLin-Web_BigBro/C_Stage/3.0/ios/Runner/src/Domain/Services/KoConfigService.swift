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
        let cacheStatus = ko_checkConfigCache()
        if cacheStatus {
            completion(true)
            return
        }
        
        let queueStatus = ko_checkRequestQueue(completion: completion)
        if queueStatus {
            return
        }
        
        ko_initiateConfigRequest(completion: completion)
    }
    
    /// Check config cache
    private func ko_checkConfigCache() -> Bool {
        let encKey = KoApp.default.ko_encKey
        let isCached = !encKey.isEmpty
        return isCached
    }
    
    /// Check request queue
    private func ko_checkRequestQueue(completion: @escaping ((_ success: Bool) -> Void)) -> Bool {
        let isRequesting = ko_isGetConfig
        
        if isRequesting {
            ko_getConfigCompletions.append(completion)
            return true
        }
        
        return false
    }
    
    /// Initiate config request
    private func ko_initiateConfigRequest(completion: @escaping ((_ success: Bool) -> Void)) {
        ko_isGetConfig = true
        
        let requestParams = ko_buildConfigRequestParams()
        let targetURL = KoApp.default.ko_getConfig
        
        ko_networkClient.ko_post(url: targetURL, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }
            
            self.ko_isGetConfig = false
            
            let isSuccess = response.ko_isSuccess()
            if !isSuccess {
                self.ko_notifyConfigFailure(completion: completion)
                return
            }
            
            self.ko_processConfigResponse(response: response, completion: completion)
        }
    }
    
    /// Build config request params
    private func ko_buildConfigRequestParams() -> [String: Any] {
        var params: [String: Any] = [:]
        params["ver"] = 0
        return params
    }
    
    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let targetURL = KoApp.default.ko_getStrategy
        
        ko_networkClient.ko_post(url: targetURL, parameters: nil) { [weak self] response in
            guard let self = self else { return }
            
            let validationResult = self.ko_validateStrategyResponse(response: response)
            if !validationResult.isValid {
                let failureResult = self.ko_buildStrategyFailureResult(errorMsg: response.ko_msg)
                completion(failureResult)
                return
            }
            
            self.ko_saveAndReturnStrategy(strategy: validationResult.data, completion: completion)
        }
    }
    
    /// Validate strategy response
    private func ko_validateStrategyResponse(response: KoNetworkResponse) -> (isValid: Bool, data: [String: Any]) {
        let isSuccess = response.ko_isSuccess()
        if !isSuccess {
            return (isValid: false, data: [:])
        }
        
        let strategyData = response.ko_data as? [String: Any]
        if strategyData == nil {
            return (isValid: false, data: [:])
        }
        
        return (isValid: true, data: strategyData!)
    }
    
    /// Build strategy failure result
    private func ko_buildStrategyFailureResult(errorMsg: String) -> [String: Any] {
        var resultMap: [String: Any] = [:]
        resultMap["result"] = false
        resultMap["msg"] = errorMsg
        return resultMap
    }
    
    /// Save and return strategy
    private func ko_saveAndReturnStrategy(strategy: [String: Any], completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_configRepository.ko_saveStrategy(strategy: strategy)
        
        let successResult = ko_buildStrategySuccessResult()
        completion(successResult)
    }
    
    /// Build strategy success result
    private func ko_buildStrategySuccessResult() -> [String: Any] {
        var resultMap: [String: Any] = [:]
        resultMap["result"] = true
        resultMap["msg"] = ""
        return resultMap
    }
    
    // MARK: - Private Methods
    
    /// 处理配置响应
    private func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        let extractionResult = ko_extractEncryptionKeys(from: response)
        if !extractionResult.isValid {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        let decryptionResult = ko_decryptConfigData(keys: extractionResult)
        if !decryptionResult.isValid {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        ko_persistConfigData(encConfig: extractionResult.dict, config: decryptionResult.json)
        ko_notifyConfigSuccess(completion: completion)
    }
    
    /// Extract encryption keys from response
    private func ko_extractEncryptionKeys(from response: KoNetworkResponse) -> (isValid: Bool, dict: [String: String], key2: String, key3: String, key4: String) {
        let responseData = response.ko_data as? [String: String]
        if responseData == nil {
            return (isValid: false, dict: [:], key2: "", key3: "", key4: "")
        }
        
        let dict = responseData!
        
        let key3Value = dict["k3"]
        let key3Decoded = ko_encryption.ko_base64Decode(string: key3Value)
        if key3Decoded == nil {
            return (isValid: false, dict: [:], key2: "", key3: "", key4: "")
        }
        
        let key2Value = dict["k2"]
        let key2Decoded = ko_encryption.ko_base64Decode(string: key2Value)
        if key2Decoded == nil {
            return (isValid: false, dict: [:], key2: "", key3: "", key4: "")
        }
        
        let key4Value = dict["k4"]
        let key4Decoded = ko_encryption.ko_base64Decode(string: key4Value)
        if key4Decoded == nil {
            return (isValid: false, dict: [:], key2: "", key3: "", key4: "")
        }
        
        return (isValid: true, dict: dict, key2: key2Decoded!, key3: key3Decoded!, key4: key4Decoded!)
    }
    
    /// Decrypt config data
    private func ko_decryptConfigData(keys: (isValid: Bool, dict: [String: String], key2: String, key3: String, key4: String)) -> (isValid: Bool, json: [String: Any]) {
        let cleanedKey4 = ko_cleanEncryptedData(data: keys.key4)
        let encryptionKey = ko_buildEncryptionKey(key2: keys.key2, key3: keys.key3)
        
        KoApp.default.ko_encKey = encryptionKey
        
        let decryptedJSON = ko_encryption.ko_aesDecryptToJSON(string: cleanedKey4, key: encryptionKey)
        if decryptedJSON == nil {
            return (isValid: false, json: [:])
        }
        
        return (isValid: true, json: decryptedJSON!)
    }
    
    /// Clean encrypted data
    private func ko_cleanEncryptedData(data: String) -> String {
        let cleaned = data.replacingOccurrences(of: "\r\n", with: "")
        return cleaned
    }
    
    /// Build encryption key
    private func ko_buildEncryptionKey(key2: String, key3: String) -> String {
        let combinedKey = key2 + key3
        return combinedKey
    }
    
    /// Persist config data
    private func ko_persistConfigData(encConfig: [String: String], config: [String: Any]) {
        ko_configRepository.ko_saveEncConfig(encConfig: encConfig)
        ko_configRepository.ko_saveConfig(config: config)
        ko_configRepository.ko_parseConfigItems(config: config)
    }
    
    /// 通知配置获取成功
    private func ko_notifyConfigSuccess(completion: @escaping ((_ success: Bool) -> Void)) {
        completion(true)
        ko_notifyQueuedCompletions(success: true)
        ko_clearCompletionQueue()
    }
    
    /// 通知配置获取失败
    private func ko_notifyConfigFailure(completion: @escaping ((_ success: Bool) -> Void)) {
        completion(false)
        ko_notifyQueuedCompletions(success: false)
        ko_clearCompletionQueue()
    }
    
    /// Notify queued completions
    private func ko_notifyQueuedCompletions(success: Bool) {
        for completionBlock in ko_getConfigCompletions {
            completionBlock(success)
        }
    }
    
    /// Clear completion queue
    private func ko_clearCompletionQueue() {
        ko_getConfigCompletions.removeAll()
    }
}
