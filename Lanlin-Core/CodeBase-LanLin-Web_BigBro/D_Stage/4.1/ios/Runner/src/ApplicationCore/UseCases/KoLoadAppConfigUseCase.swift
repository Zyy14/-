//
//  KoLoadAppConfigUseCase.swift
//  Runner
//
//  拉取应用配置与策略的用例（原 KoConfigService 编排逻辑）。
//

import Foundation

public class KoLoadAppConfigUseCase {

    private let ko_http: KoHttpPostingPort
    private let ko_configRepo: KoConfigRepositoryMutatingPort
    private let ko_symmetric: KoSymmetricDecryptPort
    private let ko_shell: KoAppShellMutableConfigPort

    private var ko_isGetConfig: Bool = false
    private var ko_getConfigCompletions: [((_ success: Bool) -> Void)] = []

    public init(
        httpPosting: KoHttpPostingPort,
        configRepository: KoConfigRepositoryMutatingPort,
        symmetricDecrypt: KoSymmetricDecryptPort,
        shellConfig: KoAppShellMutableConfigPort
    ) {
        self.ko_http = httpPosting
        self.ko_configRepo = configRepository
        self.ko_symmetric = symmetricDecrypt
        self.ko_shell = shellConfig
    }

    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        /* 原实现保留：
        if !ko_shell.ko_encKey.isEmpty {
            completion(true)
            return
        }
        if ko_isGetConfig {
            ko_getConfigCompletions.append(completion)
            return
        }
        ko_startConfigFetch(initialCompletion: completion)
        */
        let actions: [() -> Bool] = [
            { [weak self] in
                guard let self else { return false }
                if !self.ko_shell.ko_encKey.isEmpty { completion(true); return true }
                return false
            },
            { [weak self] in
                guard let self else { return false }
                if self.ko_isGetConfig { self.ko_getConfigCompletions.append(completion); return true }
                return false
            }
        ]
        let handled = actions.first(where: { $0() }) != nil
        if !handled {
            ko_startConfigFetch(initialCompletion: completion)
        }
    }

    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        let path = ko_shell.ko_getStrategy
        ko_http.ko_post(url: path, parameters: nil) { [weak self] response in
            guard let self else { return }
            guard response.ko_isSuccess(), let strategy = response.ko_data as? [String: Any] else {
                completion(["result": false, "msg": response.ko_msg])
                return
            }
            self.ko_configRepo.ko_saveStrategy(strategy: strategy)
            completion(["result": true, "msg": ""])
        }
        */
        let path = ko_shell.ko_getStrategy
        ko_http.ko_post(url: path, parameters: nil) { [weak self] response in
            guard let self else { return }
            let result = self.ko_buildStrategyResult(response: response)
            completion(result)
        }
    }
}

private extension KoLoadAppConfigUseCase {

    /// 解析策略响应并持久化，返回结果字典
    func ko_buildStrategyResult(response: KoNetworkResponse) -> [String: Any] {
        guard response.ko_isSuccess(), let strategy = response.ko_data as? [String: Any] else {
            return ["result": false, "msg": response.ko_msg]
        }
        ko_configRepo.ko_saveStrategy(strategy: strategy)
        return ["result": true, "msg": ""]
    }

    func ko_startConfigFetch(initialCompletion: @escaping ((_ success: Bool) -> Void)) {
        /* 原实现保留：
        ko_isGetConfig = true
        let parameters: [String: Any] = ["ver": 0]
        let path = ko_shell.ko_getConfig
        ko_http.ko_post(url: path, parameters: parameters) { [weak self] response in
            guard let self else { return }
            self.ko_isGetConfig = false
            guard response.ko_isSuccess() else {
                self.ko_finishConfigFetch(success: false, completion: initialCompletion)
                return
            }
            self.ko_processConfigResponse(response: response, completion: initialCompletion)
        }
        */
        ko_isGetConfig = true
        let path = ko_shell.ko_getConfig
        let handler = ko_makeConfigResponseHandler(completion: initialCompletion)
        ko_http.ko_post(url: path, parameters: ["ver": 0], completion: handler)
    }

    /// 构造配置请求的响应处理闭包
    func ko_makeConfigResponseHandler(completion: @escaping ((_ success: Bool) -> Void)) -> ((KoNetworkResponse) -> Void) {
        return { [weak self] response in
            guard let self else { return }
            self.ko_isGetConfig = false
            guard response.ko_isSuccess() else {
                self.ko_finishConfigFetch(success: false, completion: completion)
                return
            }
            self.ko_processConfigResponse(response: response, completion: completion)
        }
    }

    func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        /* 原实现保留：
        guard let dict = response.ko_data as? [String: String],
              let keys = ko_decryptedConfigKeys(from: dict) else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }
        ko_shell.ko_encKey = keys.compositeKey
        guard let json = ko_symmetric.ko_aesDecryptToJSON(string: keys.payloadKey4, key: keys.compositeKey) else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }
        ko_configRepo.ko_saveEncConfig(encConfig: dict)
        ko_configRepo.ko_saveConfig(config: json)
        ko_configRepo.ko_parseConfigItems(config: json)
        ko_finishConfigFetch(success: true, completion: completion)
        */
        let stages: [(inout [String: Any]) -> Bool] = [
            { [weak self] ctx in
                guard let self,
                      let dict = response.ko_data as? [String: String],
                      let keys = self.ko_decryptedConfigKeys(from: dict) else { return false }
                ctx["dict"] = dict
                ctx["compositeKey"] = keys.compositeKey
                ctx["payloadKey4"] = keys.payloadKey4
                return true
            },
            { [weak self] ctx in
                guard let self,
                      let compositeKey = ctx["compositeKey"] as? String,
                      let payloadKey4 = ctx["payloadKey4"] as? String else { return false }
                self.ko_shell.ko_encKey = compositeKey
                guard let json = self.ko_symmetric.ko_aesDecryptToJSON(string: payloadKey4, key: compositeKey) else { return false }
                ctx["json"] = json
                return true
            },
            { [weak self] ctx in
                guard let self,
                      let dict = ctx["dict"] as? [String: String],
                      let json = ctx["json"] as? [String: Any] else { return false }
                self.ko_configRepo.ko_saveEncConfig(encConfig: dict)
                self.ko_configRepo.ko_saveConfig(config: json)
                self.ko_configRepo.ko_parseConfigItems(config: json)
                return true
            }
        ]
        var ctx: [String: Any] = [:]
        let success = stages.allSatisfy { $0(&ctx) }
        ko_finishConfigFetch(success: success, completion: completion)
    }

    func ko_decryptedConfigKeys(from dict: [String: String]) -> (compositeKey: String, payloadKey4: String)? {
        /* 原实现保留：
        guard let key3 = ko_symmetric.ko_base64Decode(string: dict["k3"]),
              let key2 = ko_symmetric.ko_base64Decode(string: dict["k2"]),
              var key4 = ko_symmetric.ko_base64Decode(string: dict["k4"]) else {
            return nil
        }
        let crlf = "\r" + "\n"
        key4 = key4.replacingOccurrences(of: crlf, with: "")
        return (key2 + key3, key4)
        */
        let decoded = ["k2", "k3", "k4"].compactMap { k -> (String, String)? in
            guard let v = ko_symmetric.ko_base64Decode(string: dict[k]) else { return nil }
            return (k, v)
        }
        guard decoded.count == 3 else { return nil }
        let map = Dictionary(uniqueKeysWithValues: decoded)
        let crlf = "\r" + "\n"
        let cleanKey4 = map["k4"]!.replacingOccurrences(of: crlf, with: "")
        return (map["k2"]! + map["k3"]!, cleanKey4)
    }

    func ko_finishConfigFetch(success: Bool, completion: @escaping ((_ success: Bool) -> Void)) {
        /* 原实现保留：
        completion(success)
        ko_getConfigCompletions.forEach { $0(success) }
        ko_getConfigCompletions.removeAll()
        */
        let pending = ko_getConfigCompletions
        ko_getConfigCompletions = []
        ([completion] + pending).forEach { $0(success) }
    }
}
