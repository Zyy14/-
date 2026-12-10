//
//  KoConfigService.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 配置服务
public class KoConfigService {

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

    /// 获取应用配置信息
    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        if ko_shouldSkipGetConfig() {
            completion(true)
            return
        }
        if ko_isGetConfig {
            ko_getConfigCompletions.append(completion)
            return
        }
        ko_isGetConfig = true
        ko_startGetConfig(completion: completion)
    }

    private func ko_shouldSkipGetConfig() -> Bool {
        return !KoApp.default.ko_encKey.isEmpty
    }

    private func ko_startGetConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        let parameters = ["ver": 0]
        let url = KoApp.default.ko_getConfig
        ko_networkClient.ko_post(url: url, parameters: parameters) { [weak self] response in
            self?.ko_handleConfigResponse(response: response, completion: completion)
        }
    }

    private func ko_handleConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        ko_isGetConfig = false
        guard response.ko_isSuccess() else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        ko_processConfigResponse(response: response, completion: completion)
    }

    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_networkClient.ko_post(url: KoApp.default.ko_getStrategy, parameters: nil) { [weak self] response in
            self?.ko_handleStrategyResponse(response: response, completion: completion)
        }
    }

    private func ko_handleStrategyResponse(response: KoNetworkResponse, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        guard response.ko_isSuccess(), let strategy = response.ko_data as? [String: Any] else {
            completion(ko_strategyResult(success: false, msg: response.ko_msg))
            return
        }
        ko_configRepository.ko_saveStrategy(strategy: strategy)
        completion(ko_strategyResult(success: true, msg: ""))
    }

    private func ko_strategyResult(success: Bool, msg: String) -> [String: Any] {
        var out: [String: Any] = [:]
        out["result"] = success
        out["msg"] = msg
        return out
    }

    private func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        guard let decoded = ko_decodeConfigKeys(from: response) else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        let key4Normalized = decoded.key4.replacingOccurrences(of: "\r\n", with: "")
        let key = decoded.key2 + decoded.key3
        KoApp.default.ko_encKey = key
        guard let json = ko_encryption.ko_aesDecryptToJSON(string: key4Normalized, key: key) else {
            ko_notifyConfigFailure(completion: completion)
            return
        }
        ko_configRepository.ko_saveEncConfig(encConfig: decoded.dict)
        ko_configRepository.ko_saveConfig(config: json)
        ko_configRepository.ko_parseConfigItems(config: json)
        ko_notifyConfigSuccess(completion: completion)
    }

    private func ko_decodeConfigKeys(from response: KoNetworkResponse) -> (dict: [String: String], key2: String, key3: String, key4: String)? {
        guard let dict = response.ko_data as? [String: String],
              let key3 = ko_encryption.ko_base64Decode(string: dict["k3"]),
              let key2 = ko_encryption.ko_base64Decode(string: dict["k2"]),
              let key4 = ko_encryption.ko_base64Decode(string: dict["k4"]) else {
            return nil
        }
        return (dict, key2, key3, key4)
    }

    private func ko_notifyConfigSuccess(completion: @escaping ((_ success: Bool) -> Void)) {
        completion(true)
        ko_drainCompletions(success: true)
    }

    private func ko_notifyConfigFailure(completion: @escaping ((_ success: Bool) -> Void)) {
        completion(false)
        ko_drainCompletions(success: false)
    }

    private func ko_drainCompletions(success: Bool) {
        ko_getConfigCompletions.forEach { block in
            block(success)
        }
        ko_getConfigCompletions.removeAll()
    }
}
