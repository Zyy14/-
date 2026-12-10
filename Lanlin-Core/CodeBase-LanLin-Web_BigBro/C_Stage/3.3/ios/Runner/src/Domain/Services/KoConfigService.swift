//
//  KoConfigService.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 配置响应处理上下文
private class KoConfigContext: NSObject {
    var ko_key2: String = ""
    var ko_key3: String = ""
    var ko_key4: String = ""
    var ko_combinedKey: String = ""
    var ko_decryptedJSON: [String: Any]?
    var ko_rawDict: [String: String]?
}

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
        let earlyExit = ko_checkConfigCacheOrEnqueue(completion)
        if earlyExit { return }
        
        ko_isGetConfig = true
        var params: [String: Any] = [:]
        params["ver"] = 0
        
        ko_networkClient.ko_post(url: KoApp.default.ko_getConfig, parameters: params) { [weak self] response in
            guard let self = self else { return }
            self.ko_isGetConfig = false
            
            let responseValid = response.ko_isSuccess()
            if !responseValid {
                self.ko_broadcastResult(success: false, completion: completion)
                return
            }
            self.ko_processConfigResponse(response: response, completion: completion)
        }
    }
    
    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_networkClient.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { [weak self] response in
            guard let self = self else { return }
            let outcome = self.ko_parseStrategyResponse(response)
            completion(outcome)
        }
    }
    
    // MARK: - Private Methods
    
    /// 处理配置响应
    private func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        let ctx = KoConfigContext()
        guard let dict = response.ko_data as? [String: String] else {
            ko_broadcastResult(success: false, completion: completion)
            return
        }
        ctx.ko_rawDict = dict
        
        guard ko_decodeConfigKeys(ctx, dict: dict) else {
            ko_broadcastResult(success: false, completion: completion)
            return
        }
        
        KoApp.default.ko_encKey = ctx.ko_combinedKey
        
        guard let json = ko_encryption.ko_aesDecryptToJSON(string: ctx.ko_key4, key: ctx.ko_combinedKey) else {
            ko_broadcastResult(success: false, completion: completion)
            return
        }
        ctx.ko_decryptedJSON = json
        
        ko_persistConfig(ctx)
        ko_broadcastResult(success: true, completion: completion)
    }
    
    /// 检查缓存或将回调加入等待队列
    private func ko_checkConfigCacheOrEnqueue(_ completion: @escaping ((_ success: Bool) -> Void)) -> Bool {
        if !KoApp.default.ko_encKey.isEmpty {
            completion(true)
            return true
        }
        if ko_isGetConfig {
            ko_getConfigCompletions.append(completion)
            return true
        }
        return false
    }
    
    /// 解码配置密钥
    private func ko_decodeConfigKeys(_ ctx: KoConfigContext, dict: [String: String]) -> Bool {
        guard let decoded3 = ko_encryption.ko_base64Decode(string: dict["k3"]),
              let decoded2 = ko_encryption.ko_base64Decode(string: dict["k2"]),
              var decoded4 = ko_encryption.ko_base64Decode(string: dict["k4"]) else {
            return false
        }
        decoded4 = decoded4.replacingOccurrences(of: "\r\n", with: "")
        ctx.ko_key2 = decoded2
        ctx.ko_key3 = decoded3
        ctx.ko_key4 = decoded4
        ctx.ko_combinedKey = decoded2 + decoded3
        return true
    }
    
    /// 持久化配置数据
    private func ko_persistConfig(_ ctx: KoConfigContext) {
        if let raw = ctx.ko_rawDict {
            ko_configRepository.ko_saveEncConfig(encConfig: raw)
        }
        if let json = ctx.ko_decryptedJSON {
            ko_configRepository.ko_saveConfig(config: json)
            ko_configRepository.ko_parseConfigItems(config: json)
        }
    }
    
    /// 广播配置结果给所有等待的回调
    private func ko_broadcastResult(success: Bool, completion: @escaping ((_ success: Bool) -> Void)) {
        completion(success)
        let pending = Array(ko_getConfigCompletions)
        ko_getConfigCompletions.removeAll()
        pending.forEach { $0(success) }
    }
    
    /// 解析策略响应并构建结果
    private func ko_parseStrategyResponse(_ response: KoNetworkResponse) -> [String: Any] {
        guard response.ko_isSuccess(), let strategy = response.ko_data as? [String: Any] else {
            var failResult: [String: Any] = [:]
            failResult["result"] = false
            failResult["msg"] = response.ko_msg
            return failResult
        }
        ko_configRepository.ko_saveStrategy(strategy: strategy)
        var successResult: [String: Any] = [:]
        successResult["result"] = true
        successResult["msg"] = ""
        return successResult
    }
}
