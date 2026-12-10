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
    private var ko_configProcessingState: [String: Any] = [:]
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 获取应用配置信息
    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        let preCheckResult = ko_preCheckConfigState(completion)
        guard preCheckResult else { return }
        ko_executeConfigRequest(completion)
    }
    
    /// 预检配置状态
    private func ko_preCheckConfigState(_ completion: @escaping ((_ success: Bool) -> Void)) -> Bool {
        let encKey = KoApp.default.ko_encKey
        let hasExistingKey = encKey.isEmpty == false
        if hasExistingKey {
            completion(true)
            return false
        }
        if ko_isGetConfig {
            ko_getConfigCompletions.append(completion)
            return false
        }
        return true
    }
    
    /// 执行配置请求
    private func ko_executeConfigRequest(_ completion: @escaping ((_ success: Bool) -> Void)) {
        ko_isGetConfig = true
        var parameters: [String: Any] = [:]
        parameters["ver"] = 0
        ko_networkClient.ko_post(url: KoApp.default.ko_getConfig, parameters: parameters) { [weak self] response in
            guard let self = self else { return }
            self.ko_isGetConfig = false
            self.ko_handleConfigResponse(response, completion: completion)
        }
    }
    
    /// 处理配置响应
    private func ko_handleConfigResponse(_ response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        guard response.ko_isSuccess() else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        ko_processConfigResponse(response: response, completion: completion)
    }
    
    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_networkClient.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { [weak self] response in
            guard let self = self else { return }
            let result = self.ko_processStrategyResponse(response)
            completion(result)
        }
    }
    
    /// 处理策略响应
    private func ko_processStrategyResponse(_ response: KoNetworkResponse) -> [String: Any] {
        var result: [String: Any] = [:]
        let isValid = response.ko_isSuccess() && response.ko_data != nil
        guard isValid else {
            result["result"] = false
            result["msg"] = response.ko_msg
            return result
        }
        guard let strategy = response.ko_data as? [String: Any] else {
            result["result"] = false
            result["msg"] = response.ko_msg
            return result
        }
        ko_configRepository.ko_saveStrategy(strategy: strategy)
        result["result"] = true
        result["msg"] = ""
        return result
    }
    
    // MARK: - Private Methods
    
    /// 处理配置响应
    private func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        let decodeResult = ko_decodeConfigKeys(response)
        guard let keys = decodeResult else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        let processResult = ko_processDecodedKeys(keys)
        guard let configJson = processResult["json"] as? [String: Any] else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        guard let encDict = processResult["encDict"] as? [String: String] else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        ko_persistConfigData(encDict: encDict, json: configJson)
        ko_notifyConfigSuccess(completion: completion)
    }
    
    /// 解码配置密钥
    private func ko_decodeConfigKeys(_ response: KoNetworkResponse) -> [String: Any]? {
        guard let dict = response.ko_data as? [String: String] else { return nil }
        guard let k3 = ko_encryption.ko_base64Decode(string: dict["k3"]) else { return nil }
        guard let k2 = ko_encryption.ko_base64Decode(string: dict["k2"]) else { return nil }
        guard let k4 = ko_encryption.ko_base64Decode(string: dict["k4"]) else { return nil }
        var result: [String: Any] = [:]
        result["k2"] = k2
        result["k3"] = k3
        result["k4"] = k4
        result["originalDict"] = dict
        return result
    }
    
    /// 处理解码后的密钥
    private func ko_processDecodedKeys(_ keys: [String: Any]) -> [String: Any] {
        var result: [String: Any] = [:]
        let k2 = keys["k2"] as? String ?? ""
        let k3 = keys["k3"] as? String ?? ""
        var k4 = keys["k4"] as? String ?? ""
        k4 = k4.replacingOccurrences(of: "\r\n", with: "")
        let combinedKey = k2 + k3
        KoApp.default.ko_encKey = combinedKey
        guard let json = ko_encryption.ko_aesDecryptToJSON(string: k4, key: combinedKey) else {
            return result
        }
        guard let originalDict = keys["originalDict"] as? [String: String] else {
            return result
        }
        result["json"] = json
        result["encDict"] = originalDict
        return result
    }
    
    /// 持久化配置数据
    private func ko_persistConfigData(encDict: [String: String], json: [String: Any]) {
        ko_configRepository.ko_saveEncConfig(encConfig: encDict)
        ko_configRepository.ko_saveConfig(config: json)
        ko_configRepository.ko_parseConfigItems(config: json)
    }
    
    /// 通知配置获取成功
    private func ko_notifyConfigSuccess(completion: @escaping ((_ success: Bool) -> Void)) {
        ko_broadcastConfigResult(true, primaryCompletion: completion)
    }
    
    /// 通知配置获取失败
    private func ko_notifyConfigFailure(completion: @escaping ((_ success: Bool) -> Void)) {
        ko_broadcastConfigResult(false, primaryCompletion: completion)
    }
    
    /// 广播配置结果
    private func ko_broadcastConfigResult(_ success: Bool, primaryCompletion: @escaping ((_ success: Bool) -> Void)) {
        primaryCompletion(success)
        let pendingCompletions = Array(ko_getConfigCompletions)
        ko_getConfigCompletions.removeAll()
        pendingCompletions.forEach { handler in
            handler(success)
        }
    }
}
