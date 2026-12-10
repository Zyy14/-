//
//  KoLoadAppConfigUseCase.swift
//  Runner
//
//  拉取应用配置与策略的用例（原 KoConfigService 编排逻辑）。
//

import Foundation

public class KoLoadAppConfigUseCase: NSObject {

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
        super.init()
    }

    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        if !ko_shell.ko_encKey.isEmpty {
            completion(true)
            return
        }

        if ko_isGetConfig {
            ko_getConfigCompletions.append(completion)
            return
        }

        ko_startConfigFetch(initialCompletion: completion)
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
}
