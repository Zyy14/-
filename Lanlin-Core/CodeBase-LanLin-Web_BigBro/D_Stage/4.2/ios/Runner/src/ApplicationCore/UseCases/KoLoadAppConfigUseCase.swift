//
//  KoLoadAppConfigUseCase.swift
//  Runner
//
//  拉取应用配置与策略的用例（原 KoConfigService 编排逻辑）。
//

import Foundation

/// 解密后的密钥上下文，聚合复合密钥与载荷
struct KoDecryptedKeyContext {
    let compositeKey: String
    let payloadKey4: String
}

/// 配置持久化载荷，聚合 AES 解密结果与原始密文
private struct KoConfigPersistPayload {
    let json: [String: Any]
    let rawDict: [String: String]
    let compositeKey: String
}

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
        let handlers: [String: () -> Void] = [
            "ready":   { completion(true) },
            "pending": { self.ko_getConfigCompletions.append(completion) },
            "idle":    { self.ko_startConfigFetch(initialCompletion: completion) },
        ]
        let key: String
        if !ko_shell.ko_encKey.isEmpty { key = "ready" }
        else if ko_isGetConfig { key = "pending" }
        else { key = "idle" }
        handlers[key]?()
    }
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let path = ko_shell.ko_getStrategy
        ko_http.ko_post(url: path, parameters: nil) { [weak self] response in
            guard let self else { return }
            self.ko_handleStrategyResponse(response, completion: completion)
        }
    }
}

private extension KoLoadAppConfigUseCase {
    func ko_startConfigFetch(initialCompletion: @escaping ((_ success: Bool) -> Void)) {
        ko_isGetConfig = true
        let params: [String: Any] = ["ver": 0]
        ko_http.ko_post(url: ko_shell.ko_getConfig, parameters: params) { [weak self] response in
            guard let self else { return }
            self.ko_isGetConfig = false
            self.ko_routeConfigResponse(response, to: initialCompletion)
        }
    }

    /// 将网络响应路由到成功或失败分支
    func ko_routeConfigResponse(_ response: KoNetworkResponse, to completion: @escaping (_ success: Bool) -> Void) {
        guard response.ko_isSuccess() else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }
        ko_processConfigResponse(response: response, completion: completion)
    }
    func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        guard let dict = response.ko_data as? [String: String],
              let ctx = ko_decryptedConfigKeys(from: dict) else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }
        ko_shell.ko_encKey = ctx.compositeKey
        guard let payload = ko_buildPersistPayload(ctx: ctx, rawDict: dict) else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }
        ko_persistConfig(payload, completion: completion)
    }

    /// 从已解密密钥上下文构造持久化载荷
    func ko_buildPersistPayload(ctx: KoDecryptedKeyContext, rawDict: [String: String]) -> KoConfigPersistPayload? {
        guard let json = ko_symmetric.ko_aesDecryptToJSON(string: ctx.payloadKey4, key: ctx.compositeKey) else {
            return nil
        }
        return KoConfigPersistPayload(json: json, rawDict: rawDict, compositeKey: ctx.compositeKey)
    }

    /// 将持久化载荷写入仓库
    func ko_persistConfig(_ payload: KoConfigPersistPayload, completion: @escaping (_ success: Bool) -> Void) {
        ko_configRepo.ko_saveEncConfig(encConfig: payload.rawDict)
        ko_configRepo.ko_saveConfig(config: payload.json)
        ko_configRepo.ko_parseConfigItems(config: payload.json)
        ko_finishConfigFetch(success: true, completion: completion)
    }

    /// 用解密上下文完成配置持久化
    func ko_applyDecryptedConfig(ctx: KoDecryptedKeyContext, rawDict: [String: String], completion: @escaping (_ success: Bool) -> Void) {
        guard let json = ko_symmetric.ko_aesDecryptToJSON(string: ctx.payloadKey4, key: ctx.compositeKey) else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }
        [
            { self.ko_configRepo.ko_saveEncConfig(encConfig: rawDict) },
            { self.ko_configRepo.ko_saveConfig(config: json) },
            { self.ko_configRepo.ko_parseConfigItems(config: json) },
        ].forEach { $0() }
        ko_finishConfigFetch(success: true, completion: completion)
    }
    func ko_decryptedConfigKeys(from dict: [String: String]) -> KoDecryptedKeyContext? {
        guard let key2 = ko_base64Field("k2", from: dict),
              let key3 = ko_base64Field("k3", from: dict),
              let rawKey4 = ko_base64Field("k4", from: dict) else {
            return nil
        }
        let crlf = "\r" + "\n"
        let key4 = rawKey4.replacingOccurrences(of: crlf, with: "")
        return KoDecryptedKeyContext(compositeKey: key2 + key3, payloadKey4: key4)
    }

    /// 从字典中按字段名 Base64 解码
    func ko_base64Field(_ field: String, from dict: [String: String]) -> String? {
        ko_symmetric.ko_base64Decode(string: dict[field])
    }
    func ko_finishConfigFetch(success: Bool, completion: @escaping ((_ success: Bool) -> Void)) {
        var pending = ko_getConfigCompletions
        ko_getConfigCompletions.removeAll()
        pending.insert(completion, at: 0)
        pending.forEach { $0(success) }
    }

    /// 处理策略接口响应并分发结果
    func ko_handleStrategyResponse(_ response: KoNetworkResponse, completion: @escaping (_ data: [String: Any]) -> Void) {
        guard response.ko_isSuccess(), let strategy = response.ko_data as? [String: Any] else {
            completion(["result": false, "msg": response.ko_msg])
            return
        }
        ko_configRepo.ko_saveStrategy(strategy: strategy)
        completion(["result": true, "msg": ""])
    }
}
