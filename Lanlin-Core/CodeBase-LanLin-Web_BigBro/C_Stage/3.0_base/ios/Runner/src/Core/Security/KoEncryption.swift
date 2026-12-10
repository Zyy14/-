//
//  KoEncryption.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import CommonCrypto

/// 加密工具类
public class KoEncryption: NSObject {
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// Base64解码
    public func ko_base64Decode(string: String?) -> String? {
        guard let string = string, let data = Data(base64Encoded: string) else { return nil }
        return String(data: data, encoding: .utf8)
    }
    
    /// AES解密并转换为JSON
    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let cleanedBase64 = string.replacingOccurrences(of: "\r\n", with: "")
        guard let encryptedData = Data(base64Encoded: cleanedBase64) else { return nil }
        
        let keyData = key.padding(toLength: 32, withPad: "0", startingAt: 0).data(using: .utf8)!
        
        guard let decryptedData = ko_aesCrypt(data: encryptedData, keyData: keyData, operation: kCCDecrypt) else {
            return nil
        }
        
        return (try? JSONSerialization.jsonObject(with: decryptedData, options: [])) as? [String: Any]
    }
    
    /// 将字典AES加密为Base64数据
    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard JSONSerialization.isValidJSONObject(dictionary),
              let jsonData = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else {
            return nil
        }
        
        let keyData = key.padding(toLength: 32, withPad: "0", startingAt: 0).data(using: .utf8)!
        
        guard let encryptedData = ko_aesCrypt(data: jsonData, keyData: keyData, operation: kCCEncrypt) else {
            return nil
        }
        
        let base64String = encryptedData.base64EncodedString()
        return base64String.data(using: .utf8)
    }
    
    /// AES128加密方法
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        guard key.count == kCCKeySizeAES128 || key.count == kCCKeySizeAES192 || key.count == kCCKeySizeAES256 else {
            return ""
        }
        guard let inputData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else {
            return ""
        }
        
        let keyData = key.data(using: .utf8)!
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
        
        guard cryptStatus == kCCSuccess else {
            return ""
        }
        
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
        
        guard cryptStatus == kCCSuccess else {
            return nil
        }
        return buffer.prefix(numBytesProcessed)
    }
}
