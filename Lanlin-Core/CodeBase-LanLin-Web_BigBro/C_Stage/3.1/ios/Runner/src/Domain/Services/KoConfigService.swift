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
    private var ko_configKeyComponents: [String: String] = [:]
    private var ko_pendingConfigData: [String: Any]?
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 获取应用配置信息
    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        /* 原实现保留：
        if !KoApp.default.ko_encKey.isEmpty {
            completion(true)
            return
        }
        
        if ko_isGetConfig {
            ko_getConfigCompletions.append(completion)
            return
        }
        
        ko_isGetConfig = true
        let parameters = ["ver": 0]
        
        ko_networkClient.ko_post(url: KoApp.default.ko_getConfig, parameters: parameters) { [weak self] response in
            guard let self = self else { return }
            
            self.ko_isGetConfig = false
            
            guard response.ko_isSuccess() else {
                self.ko_notifyConfigFailure(completion: completion)
                return
            }
            
            self.ko_processConfigResponse(response: response, completion: completion)
        }
        */
        
        let configState = ko_determineConfigState()
        ko_handleConfigState(state: configState, completion: completion)
    }
    
    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        ko_networkClient.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { [weak self] response in
            guard let self = self else { return }
            
            guard response.ko_isSuccess(), let strategy = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": response.ko_msg])
                return
            }
            
            self.ko_configRepository.ko_saveStrategy(strategy: strategy)
            completion(["result": true, "msg": ""])
        }
        */
        
        let strategyHandler: (KoNetworkResponse) -> Void = { [weak self] response in
            guard let strongSelf = self else { return }
            let resultMap = strongSelf.ko_buildStrategyResult(response: response)
            completion(resultMap)
        }
        
        ko_networkClient.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil, completion: strategyHandler)
    }
    
    // MARK: - Private Methods
    
    /// 处理配置响应
    private func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        /* 原实现保留：
        guard let dict = response.ko_data as? [String: String],
              let key3 = ko_encryption.ko_base64Decode(string: dict["k3"]),
              let key2 = ko_encryption.ko_base64Decode(string: dict["k2"]),
              var key4 = ko_encryption.ko_base64Decode(string: dict["k4"]) else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        key4 = key4.replacingOccurrences(of: "\r\n", with: "")
        let key = key2 + key3
        KoApp.default.ko_encKey = key
        
        guard let json = ko_encryption.ko_aesDecryptToJSON(string: key4, key: key) else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        
        ko_configRepository.ko_saveEncConfig(encConfig: dict)
        ko_configRepository.ko_saveConfig(config: json)
        ko_configRepository.ko_parseConfigItems(config: json)
        
        ko_notifyConfigSuccess(completion: completion)
        */
        
        let processingPipeline: [(Any?) -> Any?] = [
            { [weak self] _ in self?.ko_extractConfigKeys(from: response) },
            { [weak self] keysData in self?.ko_assembleEncryptionKey(keysData: keysData) },
            { [weak self] keyData in self?.ko_decryptConfigData(keyData: keyData) },
            { [weak self] jsonData in self?.ko_persistConfigData(jsonData: jsonData) }
        ]
        
        var pipelineResult: Any? = response
        for stage in processingPipeline {
            pipelineResult = stage(pipelineResult)
            if pipelineResult == nil {
                ko_dispatchConfigResult(success: false, completion: completion)
                return
            }
        }
        
        ko_dispatchConfigResult(success: true, completion: completion)
    }
    
    /// 通知配置获取成功
    private func ko_notifyConfigSuccess(completion: @escaping ((_ success: Bool) -> Void)) {
        /* 原实现保留：
        completion(true)
        ko_getConfigCompletions.forEach { block in
            block(true)
        }
        ko_getConfigCompletions.removeAll()
        */
        
        ko_dispatchConfigResult(success: true, completion: completion)
    }
    
    /// 通知配置获取失败
    private func ko_notifyConfigFailure(completion: @escaping ((_ success: Bool) -> Void)) {
        /* 原实现保留：
        completion(false)
        ko_getConfigCompletions.forEach { block in
            block(false)
        }
        ko_getConfigCompletions.removeAll()
        */
        
        ko_dispatchConfigResult(success: false, completion: completion)
    }
    
    /// 判断配置状态
    private func ko_determineConfigState() -> String {
        let hasEncKey = !KoApp.default.ko_encKey.isEmpty
        if hasEncKey {
            return "ready"
        }
        
        let isRequesting = ko_isGetConfig
        if isRequesting {
            return "pending"
        }
        
        return "initial"
    }
    
    /// 处理配置状态
    private func ko_handleConfigState(state: String, completion: @escaping ((_ success: Bool) -> Void)) {
        let stateActions: [String: () -> Void] = [
            "ready": { [weak self] in
                completion(true)
            },
            "pending": { [weak self] in
                self?.ko_getConfigCompletions.append(completion)
            },
            "initial": { [weak self] in
                self?.ko_initiateConfigRequest(completion: completion)
            }
        ]
        
        if let action = stateActions[state] {
            action()
        }
    }
    
    /// 发起配置请求
    private func ko_initiateConfigRequest(completion: @escaping ((_ success: Bool) -> Void)) {
        ko_isGetConfig = true
        let requestParams = ["ver": 0]
        
        let responseHandler: (KoNetworkResponse) -> Void = { [weak self] networkResponse in
            guard let strongSelf = self else { return }
            strongSelf.ko_isGetConfig = false
            
            let isSuccess = networkResponse.ko_isSuccess()
            if isSuccess {
                strongSelf.ko_processConfigResponse(response: networkResponse, completion: completion)
            } else {
                strongSelf.ko_notifyConfigFailure(completion: completion)
            }
        }
        
        ko_networkClient.ko_post(url: KoApp.default.ko_getConfig, parameters: requestParams, completion: responseHandler)
    }
    
    /// 构建策略结果
    private func ko_buildStrategyResult(response: KoNetworkResponse) -> [String: Any] {
        let isValid = response.ko_isSuccess()
        guard isValid else {
            return ["result": false, "msg": response.ko_msg]
        }
        
        let strategyData = response.ko_data as? [String: Any]
        guard let validStrategy = strategyData else {
            return ["result": false, "msg": response.ko_msg]
        }
        
        ko_configRepository.ko_saveStrategy(strategy: validStrategy)
        return ["result": true, "msg": ""]
    }
    
    /// 提取配置密钥
    private func ko_extractConfigKeys(from response: KoNetworkResponse) -> [String: String]? {
        guard let configDict = response.ko_data as? [String: String] else {
            return nil
        }
        
        let requiredKeys = ["k2", "k3", "k4"]
        var extractedKeys: [String: String] = [:]
        
        for keyName in requiredKeys {
            guard let keyValue = configDict[keyName] else {
                return nil
            }
            guard let decodedValue = ko_encryption.ko_base64Decode(string: keyValue) else {
                return nil
            }
            extractedKeys[keyName] = decodedValue
        }
        
        ko_configKeyComponents = configDict
        return extractedKeys
    }
    
    /// 组装加密密钥
    private func ko_assembleEncryptionKey(keysData: Any?) -> [String: String]? {
        guard let keys = keysData as? [String: String] else {
            return nil
        }
        
        guard let encryptedData = keys["k4"] else {
            return nil
        }
        
        let cleanedData = encryptedData.replacingOccurrences(of: "\r\n", with: "")
        
        guard let keyPart2 = keys["k2"], let keyPart3 = keys["k3"] else {
            return nil
        }
        
        let combinedKey = keyPart2 + keyPart3
        KoApp.default.ko_encKey = combinedKey
        
        return ["data": cleanedData, "key": combinedKey]
    }
    
    /// 解密配置数据
    private func ko_decryptConfigData(keyData: Any?) -> [String: Any]? {
        guard let keyMap = keyData as? [String: String] else {
            return nil
        }
        
        guard let encryptedContent = keyMap["data"], let decryptionKey = keyMap["key"] else {
            return nil
        }
        
        let decryptedJSON = ko_encryption.ko_aesDecryptToJSON(string: encryptedContent, key: decryptionKey)
        return decryptedJSON
    }
    
    /// 持久化配置数据
    private func ko_persistConfigData(jsonData: Any?) -> Bool? {
        guard let configJSON = jsonData as? [String: Any] else {
            return nil
        }
        
        let saveOperations: [() -> Void] = [
            { [weak self] in
                guard let components = self?.ko_configKeyComponents else { return }
                self?.ko_configRepository.ko_saveEncConfig(encConfig: components)
            },
            { [weak self] in
                self?.ko_configRepository.ko_saveConfig(config: configJSON)
            },
            { [weak self] in
                self?.ko_configRepository.ko_parseConfigItems(config: configJSON)
            }
        ]
        
        saveOperations.forEach { $0() }
        return true
    }
    
    /// 分发配置结果
    private func ko_dispatchConfigResult(success: Bool, completion: @escaping ((_ success: Bool) -> Void)) {
        let allHandlers = [completion] + ko_getConfigCompletions
        
        allHandlers.forEach { handler in
            handler(success)
        }
        
        ko_getConfigCompletions.removeAll()
    }
}
