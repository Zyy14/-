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
    }
    
    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_networkClient.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { [weak self] response in
            guard let self = self else { return }
            
            guard response.ko_isSuccess(), let strategy = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": response.ko_msg])
                return
            }
            
            self.ko_configRepository.ko_saveStrategy(strategy: strategy)
            completion(["result": true, "msg": ""])
        }
    }
    
    // MARK: - Private Methods
    
    /// 处理配置响应
    private func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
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
    }
    
    /// 通知配置获取成功
    private func ko_notifyConfigSuccess(completion: @escaping ((_ success: Bool) -> Void)) {
        completion(true)
        ko_getConfigCompletions.forEach { block in
            block(true)
        }
        ko_getConfigCompletions.removeAll()
    }
    
    /// 通知配置获取失败
    private func ko_notifyConfigFailure(completion: @escaping ((_ success: Bool) -> Void)) {
        completion(false)
        ko_getConfigCompletions.forEach { block in
            block(false)
        }
        ko_getConfigCompletions.removeAll()
    }
}
