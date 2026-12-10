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
        var step = 0
        var decodedData: Data?
        var out: String?
        if step == 0 {
            if let raw = string {
                decodedData = Data(base64Encoded: raw)
            }
            step = 1
        }
        if step == 1 {
            if let d = decodedData {
                out = String(data: d, encoding: .utf8)
            }
            step = 2
        }
        return step == 2 ? out : nil
    }
    
    /// AES解密并转换为JSON
    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let cleaned = string.replacingOccurrences(of: "\r\n", with: "")
        let encryptedData: Data? = Data(base64Encoded: cleaned)
        if encryptedData == nil { return nil }
        let keyData = ko_normalizedKeyData(from: key)
        let decryptedData: Data? = ko_aesCrypt(data: encryptedData!, keyData: keyData, operation: kCCDecrypt)
        if decryptedData == nil { return nil }
        let obj: Any? = try? JSONSerialization.jsonObject(with: decryptedData!, options: [])
        return obj as? [String: Any]
    }
    
    /// 将字典AES加密为Base64数据
    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        if !JSONSerialization.isValidJSONObject(dictionary) { return nil }
        var jsonData: Data?
        do {
            jsonData = try JSONSerialization.data(withJSONObject: dictionary, options: [])
        } catch {
            return nil
        }
        guard let dataToEncrypt = jsonData else { return nil }
        let keyData = ko_normalizedKeyData(from: key)
        let encryptedData: Data? = ko_aesCrypt(data: dataToEncrypt, keyData: keyData, operation: kCCEncrypt)
        if encryptedData == nil { return nil }
        let base64String = encryptedData!.base64EncodedString()
        return base64String.data(using: .utf8)
    }
    
    /// AES128加密方法
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        let allowedLengths: Set<Int> = [kCCKeySizeAES128, kCCKeySizeAES192, kCCKeySizeAES256]
        if !allowedLengths.contains(key.count) { return "" }
        let inputData: Data
        do {
            inputData = try JSONSerialization.data(withJSONObject: data, options: .prettyPrinted)
        } catch {
            return ""
        }
        let keyData = key.data(using: .utf8)!
        let inputLength = inputData.count
        let bufferSize = inputLength + kCCBlockSizeAES128
        var buffer = Data(count: bufferSize)
        var numBytesEncrypted: Int = 0
        let cryptStatus = buffer.withUnsafeMutableBytes { (bufferBytes: UnsafeMutableRawBufferPointer) in
            inputData.withUnsafeBytes { (inputBytes: UnsafeRawBufferPointer) in
                keyData.withUnsafeBytes { (keyBytes: UnsafeRawBufferPointer) in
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
    
    /// Builds 32-byte key data from string for AES.
    private func ko_normalizedKeyData(from key: String) -> Data {
        let padded = key.padding(toLength: 32, withPad: "0", startingAt: 0)
        return padded.data(using: .utf8)!
    }
    
    /// Runs AES crypt and returns status, buffer and processed byte count (unlabeled tuple). opts: keyData (Data), operation (Int).
    private func ko_runAesCrypt(data: Data, opts: [String: Any]) -> (CCCryptorStatus, Data, size_t) {
        guard let keyData = opts["keyData"] as? Data, let operation = opts["operation"] as? Int else {
            return (CCCryptorStatus(kCCParamError), Data(), 0)
        }
        let keyLength: Int = kCCKeySizeAES256
        let dataLength: Int = data.count
        let bufferSize: Int = dataLength + kCCBlockSizeAES128
        var buffer = Data(count: bufferSize)
        var numBytesProcessed: size_t = 0
        let cryptStatus: CCCryptorStatus = buffer.withUnsafeMutableBytes { (bufferBytes: UnsafeMutableRawBufferPointer) in
            data.withUnsafeBytes { (dataBytes: UnsafeRawBufferPointer) in
                keyData.withUnsafeBytes { (keyBytes: UnsafeRawBufferPointer) in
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
        return (cryptStatus, buffer, numBytesProcessed)
    }
    
    /// AES加密/解密核心方法
    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        var opts: [String: Any] = [:]
        opts["keyData"] = keyData
        opts["operation"] = operation
        let t = ko_runAesCrypt(data: data, opts: opts)
        if t.0 != kCCSuccess { return nil }
        return t.1.prefix(t.2)
    }
}
