//
//  KoConfigServiceConfigProcessor.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 配置服务配置处理辅助类
class KoConfigServiceConfigProcessor {
    weak var configService: KoConfigService?
    
    init(configService: KoConfigService) {
        self.configService = configService
    }
    
    /// 处理配置响应
    func ko_processConfigResponse(response: KoNetworkResponse, completion: @escaping ((_ success: Bool) -> Void)) {
        guard let service = configService else {
            completion(false)
            return
        }
        
        let keysDict = ko_extractConfigKeys(response: response)
        let hasKeys = (keysDict != nil)
        
        guard hasKeys else {
            service.ko_notifyConfigFailure(completion: completion)
            return
        }
        
        let keys = keysDict!
        let encryptionKey = ko_assembleEncryptionKey(keys: keys)
        
        let k4Key = "k4"
        let encryptedData = keys[k4Key]!
        let cleanedData = ko_cleanEncryptedData(data: encryptedData)
        
        let decryptedJson = KoEncryption.ko_aesDecryptToJSON(string: cleanedData, key: encryptionKey)
        let hasJson = (decryptedJson != nil)
        
        guard hasJson else {
            service.ko_notifyConfigFailure(completion: completion)
            return
        }
        
        let json = decryptedJson!
        let repository = service.ko_configRepository
        
        repository.ko_saveEncConfig(encConfig: keys)
        repository.ko_saveConfig(config: json)
        repository.ko_parseConfigItems(config: json)
        
        service.ko_notifyConfigSuccess(completion: completion)
    }
    
    /// 提取配置密钥
    private func ko_extractConfigKeys(response: KoNetworkResponse) -> [String: String]? {
        let responseData = response.ko_data
        let dict = responseData as? [String: String]
        let hasDict = (dict != nil)
        
        guard hasDict else { return nil }
        
        let configDict = dict!
        let k3Key = "k3"
        let k2Key = "k2"
        let k4Key = "k4"
        
        let k3Encoded = configDict[k3Key]
        let k2Encoded = configDict[k2Key]
        let k4Encoded = configDict[k4Key]
        
        let hasK3 = (k3Encoded != nil)
        let hasK2 = (k2Encoded != nil)
        let hasK4 = (k4Encoded != nil)
        let hasAllKeys = hasK3 && hasK2 && hasK4
        
        guard hasAllKeys else { return nil }
        
        let k3Decoded = KoEncryption.ko_base64Decode(string: k3Encoded!)
        let k2Decoded = KoEncryption.ko_base64Decode(string: k2Encoded!)
        let k4Decoded = KoEncryption.ko_base64Decode(string: k4Encoded!)
        
        let hasK3Decoded = (k3Decoded != nil)
        let hasK2Decoded = (k2Decoded != nil)
        let hasK4Decoded = (k4Decoded != nil)
        let hasAllDecoded = hasK3Decoded && hasK2Decoded && hasK4Decoded
        
        guard hasAllDecoded else { return nil }
        
        var result: [String: String] = [:]
        result[k3Key] = k3Decoded!
        result[k2Key] = k2Decoded!
        result[k4Key] = k4Decoded!
        
        return result
    }
    
    /// 组装加密密钥
    private func ko_assembleEncryptionKey(keys: [String: String]) -> String {
        let k2Key = "k2"
        let k3Key = "k3"
        
        let k2Value = keys[k2Key]!
        let k3Value = keys[k3Key]!
        
        var keyParts: [String] = []
        keyParts.append(k2Value)
        keyParts.append(k3Value)
        
        let separator = ""
        let combinedKey = keyParts.joined(separator: separator)
        
        let app = KoApp.default
        app.ko_encKey = combinedKey
        
        return combinedKey
    }
    
    /// 清理加密数据
    private func ko_cleanEncryptedData(data: String) -> String {
        let lineBreak1 = "\r\n"
        let lineBreak2 = "\r"
        let lineBreak3 = "\n"
        let replacement = ""
        
        var cleanedData = data
        cleanedData = cleanedData.replacingOccurrences(of: lineBreak1, with: replacement)
        cleanedData = cleanedData.replacingOccurrences(of: lineBreak2, with: replacement)
        cleanedData = cleanedData.replacingOccurrences(of: lineBreak3, with: replacement)
        
        return cleanedData
    }
}
