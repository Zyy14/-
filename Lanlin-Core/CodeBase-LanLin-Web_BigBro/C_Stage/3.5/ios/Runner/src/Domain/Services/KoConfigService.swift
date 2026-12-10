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
        
        
        let preCheckContext = ko_evaluateConfigPreConditions(completion: completion)
        let shouldProceed = preCheckContext["proceed"] as? Bool ?? false
        guard shouldProceed else {
            return
        }
        
        let requestParams = ["ver": 0]
        let responseProcessor: (KoNetworkResponse) -> Void = { [weak self] networkResponse in
            guard let strongSelf = self else { return }
            strongSelf.ko_isGetConfig = false
            
            let responseValid = networkResponse.ko_isSuccess()
            if responseValid {
                strongSelf.ko_processConfigResponse(response: networkResponse, completion: completion)
            } else {
                strongSelf.ko_notifyConfigFailure(completion: completion)
            }
        }
        
        ko_networkClient.ko_post(url: KoApp.default.ko_getConfig, parameters: requestParams, completion: responseProcessor)
    }
    
    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        
        let strategyHandler: (KoNetworkResponse) -> Void = { [weak self] response in
            guard let strongSelf = self else { return }
            let outcome = strongSelf.ko_assembleStrategyOutcome(response: response)
            completion(outcome)
        }
        
        ko_networkClient.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil, completion: strategyHandler)
    }
    
    // MARK: - Private Methods
    
    /// 评估配置预条件
    private func ko_evaluateConfigPreConditions(completion: @escaping ((_ success: Bool) -> Void)) -> [String: Any] {
        var evaluationContext: [String: Any] = ["proceed": true]
        
        let encKeyPresent = !KoApp.default.ko_encKey.isEmpty
        if encKeyPresent {
            completion(true)
            evaluationContext["proceed"] = false
            return evaluationContext
        }
        
        let requestInProgress = ko_isGetConfig
        if requestInProgress {
            ko_getConfigCompletions.append(completion)
            evaluationContext["proceed"] = false
            return evaluationContext
        }
        
        ko_isGetConfig = true
        return evaluationContext
    }
    
    /// 处理配置响应
    private func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        
        
        guard let rawDict = response.ko_data as? [String: String] else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        let decryptionBundle = ko_extractAndDecryptKeys(sourceDict: rawDict)
        guard let configJson = decryptionBundle["config"] as? [String: Any],
              let encryptedDict = decryptionBundle["encrypted"] as? [String: String] else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        ko_commitConfigToPersistence(encDict: encryptedDict, configData: configJson)
        ko_notifyConfigSuccess(completion: completion)
    }
    
    /// 提取并解密密钥
    private func ko_extractAndDecryptKeys(sourceDict: [String: String]) -> [String: Any] {
        var bundle: [String: Any] = [:]
        
        guard let decodedK3 = ko_encryption.ko_base64Decode(string: sourceDict["k3"]),
              let decodedK2 = ko_encryption.ko_base64Decode(string: sourceDict["k2"]),
              let decodedK4Raw = ko_encryption.ko_base64Decode(string: sourceDict["k4"]) else {
            return bundle
        }
        
        let sanitizedK4 = decodedK4Raw.replacingOccurrences(of: "\r\n", with: "")
        let compositeKey = decodedK2 + decodedK3
        KoApp.default.ko_encKey = compositeKey
        
        guard let decryptedJson = ko_encryption.ko_aesDecryptToJSON(string: sanitizedK4, key: compositeKey) else {
            return bundle
        }
        
        bundle["config"] = decryptedJson
        bundle["encrypted"] = sourceDict
        return bundle
    }
    
    /// 提交配置到持久层
    private func ko_commitConfigToPersistence(encDict: [String: String], configData: [String: Any]) {
        ko_configRepository.ko_saveEncConfig(encConfig: encDict)
        ko_configRepository.ko_saveConfig(config: configData)
        ko_configRepository.ko_parseConfigItems(config: configData)
    }
    
    /// 组装策略结果
    private func ko_assembleStrategyOutcome(response: KoNetworkResponse) -> [String: Any] {
        let responseSuccessful = response.ko_isSuccess()
        guard responseSuccessful else {
            return ["result": false, "msg": response.ko_msg]
        }
        
        guard let strategyData = response.ko_data as? [String: Any] else {
            return ["result": false, "msg": response.ko_msg]
        }
        
        ko_configRepository.ko_saveStrategy(strategy: strategyData)
        return ["result": true, "msg": ""]
    }
    
    /// 通知配置获取成功
    private func ko_notifyConfigSuccess(completion: @escaping ((_ success: Bool) -> Void)) {
        
        ko_broadcastConfigOutcome(succeeded: true, primaryHandler: completion)
    }
    
    /// 通知配置获取失败
    private func ko_notifyConfigFailure(completion: @escaping ((_ success: Bool) -> Void)) {
        
        ko_broadcastConfigOutcome(succeeded: false, primaryHandler: completion)
    }
    
    /// 广播配置结果
    private func ko_broadcastConfigOutcome(succeeded: Bool, primaryHandler: @escaping ((_ success: Bool) -> Void)) {
        primaryHandler(succeeded)
        
        let pendingHandlers = ko_getConfigCompletions
        
        pendingHandlers.forEach { handler in
            handler(succeeded)
        }
        
        ko_getConfigCompletions.removeAll()
    }
}
