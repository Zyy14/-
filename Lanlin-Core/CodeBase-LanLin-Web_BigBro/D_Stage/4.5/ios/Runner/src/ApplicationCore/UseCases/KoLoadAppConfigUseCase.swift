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
        let alreadyLoaded = !ko_shell.ko_encKey.isEmpty
        let dispatched = ko_pendingOrElse(alreadyLoaded: alreadyLoaded, completion: completion)
        if !dispatched {
            ko_startConfigFetch(initialCompletion: completion)
        }
    }

    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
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
    }
}

private extension KoLoadAppConfigUseCase {

    /// 处理已加载或正在加载的短路逻辑，返回是否已分发（无需继续发起请求）
    func ko_pendingOrElse(alreadyLoaded: Bool, completion: @escaping ((_ success: Bool) -> Void)) -> Bool {
        if alreadyLoaded {
            completion(true)
            return true
        }
        if ko_isGetConfig {
            ko_getConfigCompletions.append(completion)
            return true
        }
        return false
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

    func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        let maybeDict = response.ko_data as? [String: String]
        let maybeKeys = maybeDict.flatMap { ko_decryptedConfigKeys(from: $0) }
        let maybeJSON: [String: Any]? = maybeKeys.flatMap { keys in
            ko_symmetric.ko_aesDecryptToJSON(string: keys.payloadKey4, key: keys.compositeKey)
        }

        guard let dict = maybeDict, let keys = maybeKeys, let json = maybeJSON else {
            ko_finishConfigFetch(success: false, completion: completion)
            return
        }

        ko_shell.ko_encKey = keys.compositeKey
        ko_applyConfigPersistence(dict: dict, json: json)
        ko_finishConfigFetch(success: true, completion: completion)
    }

    /// 将解密后的配置按序写入仓储
    func ko_applyConfigPersistence(dict: [String: String], json: [String: Any]) {
        ko_configRepo.ko_saveEncConfig(encConfig: dict)
        ko_configRepo.ko_saveConfig(config: json)
        ko_configRepo.ko_parseConfigItems(config: json)
    }

    func ko_decryptedConfigKeys(from dict: [String: String]) -> (compositeKey: String, payloadKey4: String)? {
        let fieldNames = ["k3", "k2", "k4"]
        let decoded = fieldNames.reduce(into: [String: String]()) { acc, field in
            if let val = ko_symmetric.ko_base64Decode(string: dict[field]) {
                acc[field] = val
            }
        }
        guard decoded.count == fieldNames.count,
              let key3 = decoded["k3"],
              let key2 = decoded["k2"],
              let rawKey4 = decoded["k4"] else {
            return nil
        }
        let crlf = "\r" + "\n"
        let key4 = rawKey4.replacingOccurrences(of: crlf, with: "")
        return (key2 + key3, key4)
    }

    func ko_finishConfigFetch(success: Bool, completion: @escaping ((_ success: Bool) -> Void)) {
        completion(success)
        ko_getConfigCompletions.forEach { $0(success) }
        ko_getConfigCompletions.removeAll()
    }
}
