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
    private var ko_getConfigCompletions: Array<((_ success: Bool) -> Void)> = Array<((_ success: Bool) -> Void)>()
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 获取应用配置信息
    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        var phase = 0
        if phase == 0 {
            if !KoApp.default.ko_encKey.isEmpty {
                completion(true)
                return
            }
            phase = 1
        }
        if phase == 1 {
            if ko_isGetConfig {
                ko_getConfigCompletions.append(completion)
                return
            }
            ko_isGetConfig = true
            phase = 2
        }
        if phase == 2 {
            let parameters = ko_configRequestParams()
            ko_networkClient.ko_post(url: KoApp.default.ko_getConfig, parameters: parameters) { [weak self] response in
                guard let self = self else { return }
                self.ko_isGetConfig = false
                if !response.ko_isSuccess() {
                    self.ko_notifyConfigFailure(completion: completion)
                    return
                }
                self.ko_processConfigResponse(response: response, completion: completion)
            }
        }
    }
    
    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_networkClient.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { [weak self] response in
            guard let self = self else { return }
            var step = 0
            if step == 0 {
                if !response.ko_isSuccess() {
                    completion(self.ko_strategyResult(success: false, msg: response.ko_msg))
                    return
                }
                step = 1
            }
            if step == 1 {
                guard let strategy = response.ko_data as? [String: Any] else {
                    completion(self.ko_strategyResult(success: false, msg: response.ko_msg))
                    return
                }
                self.ko_configRepository.ko_saveStrategy(strategy: strategy)
                completion(self.ko_strategyResult(success: true, msg: ""))
            }
        }
    }
    
    // MARK: - Private Methods
    
    /// 构建配置请求参数字典
    private func ko_configRequestParams() -> [String: Any] {
        var parameters = Dictionary<String, Any>()
        var step = 0
        while step < 1 {
            if step == 0 {
                parameters["ver"] = 0
                step = step + 1
            }
        }
        return parameters
    }
    
    /// 构建策略结果字典
    private func ko_strategyResult(success: Bool, msg: String) -> [String: Any] {
        var map = Dictionary<String, Any>()
        var step = 0
        while step < 2 {
            if step == 0 {
                map["result"] = success
                step = step + 1
            } else if step == 1 {
                map["msg"] = msg
                step = step + 1
            }
        }
        return map
    }
    
    /// 解析配置响应中的 k2/k3/k4 并 Base64 解码，返回 (key2, key3, key4 去除换行)
    private func ko_decodeConfigKeys(dict: [String: String]) -> (String, String, String)? {
        var step = 0
        var key2: String? = nil
        var key3: String? = nil
        var key4Raw: String? = nil
        if step == 0 {
            key2 = ko_encryption.ko_base64Decode(string: dict["k2"])
            step = 1
        }
        if step == 1 {
            key3 = ko_encryption.ko_base64Decode(string: dict["k3"])
            step = 2
        }
        if step == 2 {
            key4Raw = ko_encryption.ko_base64Decode(string: dict["k4"])
            step = 3
        }
        if step == 3 {
            if let k2 = key2, let k3 = key3, let k4 = key4Raw {
                let key4 = k4.replacingOccurrences(of: "\r\n", with: "")
                return (k2, k3, key4)
            }
        }
        return nil
    }
    
    /// 处理配置响应
    private func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        var step = 0
        var dict: [String: String]? = nil
        var keys: (String, String, String)? = nil
        if step == 0 {
            dict = response.ko_data as? [String: String]
            step = 1
        }
        if step == 1 {
            if let d = dict {
                keys = ko_decodeConfigKeys(dict: d)
            }
            if keys == nil {
                ko_notifyConfigFailure(completion: completion)
                return
            }
            step = 2
        }
        if step == 2 {
            let key2 = keys!.0
            let key3 = keys!.1
            let key4 = keys!.2
            let key = key2 + key3
            KoApp.default.ko_encKey = key
            guard let json = ko_encryption.ko_aesDecryptToJSON(string: key4, key: key) else {
                ko_notifyConfigFailure(completion: completion)
                return
            }
            ko_configRepository.ko_saveEncConfig(encConfig: dict!)
            ko_configRepository.ko_saveConfig(config: json)
            ko_configRepository.ko_parseConfigItems(config: json)
            ko_notifyConfigSuccess(completion: completion)
        }
    }
    
    /// 通知配置获取成功
    private func ko_notifyConfigSuccess(completion: @escaping ((_ success: Bool) -> Void)) {
        completion(true)
        var idx = 0
        let count = ko_getConfigCompletions.count
        while idx < count {
            let block = ko_getConfigCompletions[idx]
            block(true)
            idx = idx + 1
        }
        ko_getConfigCompletions.removeAll()
    }
    
    /// 通知配置获取失败
    private func ko_notifyConfigFailure(completion: @escaping ((_ success: Bool) -> Void)) {
        completion(false)
        var idx = 0
        let count = ko_getConfigCompletions.count
        while idx < count {
            let block = ko_getConfigCompletions[idx]
            block(false)
            idx = idx + 1
        }
        ko_getConfigCompletions.removeAll()
    }
}
