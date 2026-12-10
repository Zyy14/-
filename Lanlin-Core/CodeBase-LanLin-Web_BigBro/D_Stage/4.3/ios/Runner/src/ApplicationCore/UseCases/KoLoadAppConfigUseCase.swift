//
//  KoLoadAppConfigUseCase.swift
//  Runner
//
//  拉取应用配置与策略的用例（原 KoConfigService 编排逻辑）。
//

import Foundation

/// 配置加载状态机节点
private struct KoFetchState {
    var isLoading: Bool
    var pendingCallbacks: [(Bool) -> Void]

    static var idle: KoFetchState { KoFetchState(isLoading: false, pendingCallbacks: []) }
}

public class KoLoadAppConfigUseCase {

    private let ko_http: KoHttpPostingPort
    private let ko_configRepo: KoConfigRepositoryMutatingPort
    private let ko_symmetric: KoSymmetricDecryptPort
    private let ko_shell: KoAppShellMutableConfigPort

    private var ko_fetchState: KoFetchState = .idle

    private var ko_isGetConfig: Bool {
        get { ko_fetchState.isLoading }
        set { ko_fetchState.isLoading = newValue }
    }
    private var ko_getConfigCompletions: [((_ success: Bool) -> Void)] {
        get { ko_fetchState.pendingCallbacks }
        set { ko_fetchState.pendingCallbacks = newValue }
    }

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
        let stateHandler: [() -> Bool] = [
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
        let handled = stateHandler.first(where: { $0() }) != nil
        if !handled {
            ko_startConfigFetch(initialCompletion: completion)
        }
    }

    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let path = ko_shell.ko_getStrategy
        ko_http.ko_post(url: path, parameters: nil) { [weak self] response in
            guard let self else { return }
            let result = self.ko_buildStrategyResult(from: response)
            if let strategy = result["strategy"] as? [String: Any] {
                self.ko_configRepo.ko_saveStrategy(strategy: strategy)
                completion(["result": true, "msg": ""])
            } else {
                completion(["result": false, "msg": response.ko_msg])
            }
        }
    }
}

private extension KoLoadAppConfigUseCase {

    /// 从网络响应构建策略中间结果
    func ko_buildStrategyResult(from response: KoNetworkResponse) -> [String: Any] {
        if response.ko_isSuccess(), let strategy = response.ko_data as? [String: Any] {
            return ["strategy": strategy]
        }
        return ["msg": response.ko_msg]
    }

    func ko_startConfigFetch(initialCompletion: @escaping ((_ success: Bool) -> Void)) {
        ko_isGetConfig = true
        let parameters: [String: Any] = ["ver": 0]
        let path = ko_shell.ko_getConfig

        ko_http.ko_post(url: path, parameters: parameters) { [weak self] response in
            guard let self else { return }

            self.ko_isGetConfig = false
            let proceed = response.ko_isSuccess()
            let next: (Bool) -> Void = { [weak self] ok in
                guard let self else { return }
                if ok {
                    self.ko_processConfigResponse(response: response, completion: initialCompletion)
                } else {
                    self.ko_finishConfigFetch(success: false, completion: initialCompletion)
                }
            }
            next(proceed)
        }
    }

    func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        guard let dict = response.ko_data as? [String: String] else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }
        ko_applyDecryptedConfig(from: dict, completion: completion)
    }

    /// 解密密钥并持久化配置，树形决策替代线性 guard 链
    func ko_applyDecryptedConfig(from dict: [String: String], completion: @escaping ((_ success: Bool) -> Void)) {
        guard let keys = ko_decryptedConfigKeys(from: dict) else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }

        ko_shell.ko_encKey = keys.compositeKey

        let decrypted = ko_symmetric.ko_aesDecryptToJSON(string: keys.payloadKey4, key: keys.compositeKey)
        switch decrypted {
        case .none:
            ko_finishConfigFetch(success: false, completion: completion)
        case .some(let json):
            [
                { self.ko_configRepo.ko_saveEncConfig(encConfig: dict) },
                { self.ko_configRepo.ko_saveConfig(config: json) },
                { self.ko_configRepo.ko_parseConfigItems(config: json) }
            ].forEach { $0() }
            ko_finishConfigFetch(success: true, completion: completion)
        }
    }

    func ko_decryptedConfigKeys(from dict: [String: String]) -> (compositeKey: String, payloadKey4: String)? {
        let decoded = ["k3", "k2", "k4"].map { ko_symmetric.ko_base64Decode(string: dict[$0]) }
        guard decoded.allSatisfy({ $0 != nil }),
              let key3 = decoded[0], let key2 = decoded[1], var key4 = decoded[2] else {
            return nil
        }
        let crlf = "\r" + "\n"
        key4 = key4.replacingOccurrences(of: crlf, with: "")
        return (key2 + key3, key4)
    }

    func ko_finishConfigFetch(success: Bool, completion: @escaping ((_ success: Bool) -> Void)) {
        let allCallbacks = [completion] + ko_getConfigCompletions
        ko_getConfigCompletions = []
        allCallbacks.forEach { $0(success) }
    }
}
