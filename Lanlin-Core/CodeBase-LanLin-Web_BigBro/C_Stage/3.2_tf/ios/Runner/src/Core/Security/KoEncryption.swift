//
//  KoEncryption.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import CommonCrypto

/// 加密工具类
public class KoEncryption {
    // MARK: - Public Methods
    
    /// Base64解码
    public func ko_base64Decode(string: String?) -> String? {
        guard let data = ko_base64DataFromString(string: string) else { return nil }
        return ko_utf8StringFromData(data: data)
    }
    
    /// AES解密并转换为JSON
    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let cleaned = ko_cleanedBase64ForDecode(string: string)
        guard let encryptedData = Data(base64Encoded: cleaned) else { return nil }
        guard let keyData = ko_keyDataPadded(key: key) else { return nil }
        guard let decryptedData = ko_aesCrypt(data: encryptedData, keyData: keyData, operation: kCCDecrypt) else { return nil }
        return ko_jsonFromDecryptedData(data: decryptedData)
    }
    
    /// 将字典AES加密为Base64数据
    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        if !JSONSerialization.isValidJSONObject(dictionary) { return nil }
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else { return nil }
        guard let keyData = ko_keyDataPadded(key: key) else { return nil }
        guard let encryptedData = ko_aesCrypt(data: jsonData, keyData: keyData, operation: kCCEncrypt) else { return nil }
        let base64String = encryptedData.base64EncodedString()
        return base64String.data(using: .utf8)
    }
    
    /// AES128加密方法
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        let keyLen = key.count
        if keyLen != kCCKeySizeAES128 && keyLen != kCCKeySizeAES192 && keyLen != kCCKeySizeAES256 { return "" }
        var opts = JSONSerialization.WritingOptions.prettyPrinted
        guard let inputData = try? JSONSerialization.data(withJSONObject: data, options: opts) else { return "" }
        guard let keyData = key.data(using: .utf8) else { return "" }
        let inputLength = inputData.count
        let bufferSize = inputLength + kCCBlockSizeAES128
        var buffer = Data(count: bufferSize)
        var numBytesEncrypted = 0
        let cryptStatus = buffer.withUnsafeMutableBytes { bufferBytes in
            inputData.withUnsafeBytes { inputBytes in
                keyData.withUnsafeBytes { keyBytes in
                    CCCrypt(
                        CCOperation(kCCEncrypt),
                        CCAlgorithm(kCCAlgorithmAES128),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyBytes.baseAddress, key.count,
                        nil,
                        inputBytes.baseAddress, inputLength,
                        bufferBytes.baseAddress, bufferSize,
                        &numBytesEncrypted
                    )
                }
            }
        }
        if cryptStatus != kCCSuccess { return "" }
        let encryptedData = buffer.prefix(numBytesEncrypted)
        return encryptedData.base64EncodedString()
    }
    
    // MARK: - Public Methods (Internal)
    
    /// AES加密/解密核心方法
    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let keyLength = kCCKeySizeAES256
        let dataLength = data.count
        let bufferSize = dataLength + kCCBlockSizeAES128
        var buffer = Data(count: bufferSize)
        var numBytesProcessed: size_t = 0
        let cryptStatus = buffer.withUnsafeMutableBytes { bufferBytes in
            data.withUnsafeBytes { dataBytes in
                keyData.withUnsafeBytes { keyBytes in
                    CCCrypt(CCOperation(operation),
                            CCAlgorithm(kCCAlgorithmAES),
                            CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                            keyBytes.baseAddress, keyLength,
                            nil,
                            dataBytes.baseAddress, dataLength,
                            bufferBytes.baseAddress, bufferSize,
                            &numBytesProcessed)
                }
            }
        }
        if cryptStatus != kCCSuccess { return nil }
        return buffer.prefix(numBytesProcessed)
    }
    
    private func ko_base64DataFromString(string: String?) -> Data? {
        guard let s = string else { return nil }
        return Data(base64Encoded: s)
    }
    
    private func ko_utf8StringFromData(data: Data) -> String? {
        return String(data: data, encoding: .utf8)
    }
    
    private func ko_keyDataPadded(key: String) -> Data? {
        let padded = key.padding(toLength: 32, withPad: "0", startingAt: 0)
        return padded.data(using: .utf8)
    }
    
    private func ko_cleanedBase64ForDecode(string: String) -> String {
        return string.replacingOccurrences(of: "\r\n", with: "")
    }
    
    private func ko_jsonFromDecryptedData(data: Data) -> [String: Any]? {
        return (try? JSONSerialization.jsonObject(with: data, options: [])) as? [String: Any]
    }
}
