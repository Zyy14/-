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
    public static func ko_base64Decode(string: String?) -> String? {
        guard let validInput = string, !validInput.isEmpty else { return nil }
        guard let decodedData = Data(base64Encoded: validInput) else { return nil }
        
        let resultText = String(data: decodedData, encoding: .utf8)
        return resultText
    }
    
    /// AES解密并转换为JSON
    public static func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let sanitized = string.replacingOccurrences(of: "\r\n", with: "")
        guard let encryptedBytes = Data(base64Encoded: sanitized) else { return nil }
        
        let keyBytes = ko_prepareCryptKey(key)
        guard let plainData = ko_aesCrypt(data: encryptedBytes, keyData: keyBytes, operation: kCCDecrypt) else {
            return nil
        }
        
        let jsonResult = try? JSONSerialization.jsonObject(with: plainData, options: [])
        return jsonResult as? [String: Any]
    }
    
    /// 将字典AES加密为Base64数据
    public static func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard JSONSerialization.isValidJSONObject(dictionary),
              let jsonBytes = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else {
            return nil
        }
        
        let keyBytes = ko_prepareCryptKey(key)
        guard let cipherData = ko_aesCrypt(data: jsonBytes, keyData: keyBytes, operation: kCCEncrypt) else {
            return nil
        }
        
        let base64Text = cipherData.base64EncodedString()
        return base64Text.data(using: .utf8)
    }
    
    /// 准备加密密钥
    private static func ko_prepareCryptKey(_ key: String) -> Data {
        let paddedKey = key.padding(toLength: 32, withPad: "0", startingAt: 0)
        return paddedKey.data(using: .utf8)!
    }
    
    /// AES128加密方法
    public static func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        guard key.count == kCCKeySizeAES128 || key.count == kCCKeySizeAES192 || key.count == kCCKeySizeAES256 else {
            return ""
        }
        guard let inputData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else {
            return ""
        }
        
        let keyBytes = key.data(using: .utf8)!
        let encrypted = ko_executeAES128Crypt(input: inputData, key: keyBytes, keyLength: key.count)
        guard let result = encrypted else { return "" }
        
        return result.base64EncodedString()
    }
    
    /// 执行AES128加密
    private static func ko_executeAES128Crypt(input: Data, key: Data, keyLength: Int) -> Data? {
        let dataLength = input.count
        let bufferLength = dataLength + kCCBlockSizeAES128
        var outputBuffer = Data(count: bufferLength)
        
        var processedBytes = 0
        let statusCode = outputBuffer.withUnsafeMutableBytes { outPtr in
            input.withUnsafeBytes { inPtr in
                key.withUnsafeBytes { keyPtr in
                    CCCrypt(
                        CCOperation(kCCEncrypt),
                        CCAlgorithm(kCCAlgorithmAES128),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyPtr.baseAddress, keyLength,
                        nil,
                        inPtr.baseAddress, dataLength,
                        outPtr.baseAddress, bufferLength,
                        &processedBytes
                    )
                }
            }
        }
        
        guard statusCode == kCCSuccess else { return nil }
        return outputBuffer.prefix(processedBytes)
    }
    
    // MARK: - Public Methods (Internal)
    
    /// AES加密/解密核心方法
    public static func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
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
        
        guard cryptStatus == kCCSuccess else {
            return nil
        }
        return buffer.prefix(numBytesProcessed)
    }
}
