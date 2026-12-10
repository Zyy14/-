//
//  KoLoadAppConfigUseCase.swift
//  Runner
//
//  拉取应用配置与策略的用例（原 KoConfigService 编排逻辑）。
//

import Foundation

/// 配置解析上下文，聚合解析过程中的中间产物
private struct KoConfigDecodeContext {
    let rawDict: [String: String]
    let compositeKey: String
    let payload: String
}

public class KoLoadAppConfigUseCase {

    private let ko_http: KoHttpPostingPort
    private let ko_configRepo: KoConfigRepositoryMutatingPort
    private let ko_symmetric: KoSymmetricDecryptPort
    private let ko_shell: KoAppShellMutableConfigPort

    private var ko_isGetConfig: Bool = false
    private var ko_getConfigCompletions: [((_ success: Bool) -> Void)] = []

    /// D2: 将持久化行为注册为可替换的 handler，解耦直接依赖调用
    private var ko_persistHandlers: [(KoConfigRepositoryMutatingPort, [String: Any], [String: String]) -> Void] = []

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
        ko_registerPersistHandlers()
    }

    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        
        let alreadyLoaded = !ko_shell.ko_encKey.isEmpty
        let pendingHandlers: [(Bool) -> Void] = alreadyLoaded ? [completion] : []
        if !pendingHandlers.isEmpty {
            pendingHandlers.forEach { $0(true) }
            return
        }
        let shouldQueue = ko_isGetConfig
        switch shouldQueue {
        case true:
            ko_getConfigCompletions.append(completion)
        case false:
            ko_startConfigFetch(initialCompletion: completion)
        }
    }

    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        let path = ko_shell.ko_getStrategy
        ko_http.ko_post(url: path, parameters: nil) { [weak self] response in
            guard let self else { return }
            let result = self.ko_extractStrategyResult(from: response)
            result.strategy.map { self.ko_configRepo.ko_saveStrategy(strategy: $0) }
            completion(result.output)
        }
    }
}

private extension KoLoadAppConfigUseCase {

    /// D2: 注册持久化 handler 链，解耦 repo 依赖的直接调用顺序
    func ko_registerPersistHandlers() {
        ko_persistHandlers = [
            { repo, _, enc in repo.ko_saveEncConfig(encConfig: enc) },
            { repo, json, _ in repo.ko_saveConfig(config: json) },
            { repo, json, _ in repo.ko_parseConfigItems(config: json) },
        ]
    }

    func ko_startConfigFetch(initialCompletion: @escaping ((_ success: Bool) -> Void)) {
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
    }

    /// E3: 以 Builder 风格将解析流程提升为抽象链——提取上下文 → 写入 encKey → 解密 → 持久化
    func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        
        guard let ctx = ko_buildDecodeContext(from: response) else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }
        ko_shell.ko_encKey = ctx.compositeKey
        guard let json = ko_symmetric.ko_aesDecryptToJSON(string: ctx.payload, key: ctx.compositeKey) else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }
        ko_persistHandlers.forEach { $0(ko_configRepo, json, ctx.rawDict) }
        ko_finishConfigFetch(success: true, completion: completion)
    }

    /// E3: 将提取 + 解码密钥的逻辑提升为返回上下文对象，替代原 tuple 直接散传
    func ko_buildDecodeContext(from response: KoNetworkResponse) -> KoConfigDecodeContext? {
        guard let dict = response.ko_data as? [String: String] else { return nil }
        return ko_decryptedConfigKeys(from: dict).map {
            KoConfigDecodeContext(rawDict: dict, compositeKey: $0.compositeKey, payload: $0.payloadKey4)
        }
    }

    func ko_decryptedConfigKeys(from dict: [String: String]) -> (compositeKey: String, payloadKey4: String)? {
        guard let key3 = ko_symmetric.ko_base64Decode(string: dict["k3"]),
              let key2 = ko_symmetric.ko_base64Decode(string: dict["k2"]),
              var key4 = ko_symmetric.ko_base64Decode(string: dict["k4"]) else {
            return nil
        }

        let crlf = "\r" + "\n"
        key4 = key4.replacingOccurrences(of: crlf, with: "")

        return (key2 + key3, key4)
    }

    func ko_finishConfigFetch(success: Bool, completion: @escaping ((_ success: Bool) -> Void)) {
        completion(success)
        ko_getConfigCompletions.forEach { $0(success) }
        ko_getConfigCompletions.removeAll()
    }

    /// D2: 将 strategy 响应解析抽离为纯函数，解耦 response 直接操作与业务逻辑
    func ko_extractStrategyResult(from response: KoNetworkResponse) -> (strategy: [String: Any]?, output: [String: Any]) {
        guard response.ko_isSuccess(), let strategy = response.ko_data as? [String: Any] else {
            return (nil, ["result": false, "msg": response.ko_msg])
        }
        return (strategy, ["result": true, "msg": ""])
    }
}
