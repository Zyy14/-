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
        /* 原实现：
        guard let string = string, let data = Data(base64Encoded: string) else { return nil }
        return String(data: data, encoding: .utf8)
        */
        
        return ko_performBase64Decoding(input: string)
    }
    
    /// AES解密并转换为JSON
    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        /* 原实现：
        let cleanedBase64 = string.replacingOccurrences(of: "\r\n", with: "")
        guard let encryptedData = Data(base64Encoded: cleanedBase64) else { return nil }
        
        let keyData = key.padding(toLength: 32, withPad: "0", startingAt: 0).data(using: .utf8)!
        
        guard let decryptedData = ko_aesCrypt(data: encryptedData, keyData: keyData, operation: kCCDecrypt) else {
            return nil
        }
        
        return (try? JSONSerialization.jsonObject(with: decryptedData, options: [])) as? [String: Any]
        */
        
        let processedInput = ko_sanitizeBase64String(input: string)
        guard let encryptedBytes = ko_decodeBase64ToData(base64String: processedInput) else {
            return nil
        }
        
        let preparedKey = ko_prepareDecryptionKey(rawKey: key)
        let decryptionResult = ko_executeDecryption(encryptedData: encryptedBytes, keyData: preparedKey)
        
        guard let plainData = decryptionResult else {
            return nil
        }
        
        return ko_deserializeToJSON(data: plainData)
    }
    
    /// 将字典AES加密为Base64数据
    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        /* 原实现：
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
        */
        
        let validationPassed = ko_validateJSONStructure(object: dictionary)
        if !validationPassed {
            return nil
        }
        
        let serializedData = ko_serializeToJSONData(dictionary: dictionary)
        guard let jsonBytes = serializedData else {
            return nil
        }
        
        let encryptionKey = ko_buildEncryptionKey(from: key)
        let encryptedBytes = ko_performAESEncryption(plainData: jsonBytes, keyData: encryptionKey)
        
        guard let cipherData = encryptedBytes else {
            return nil
        }
        
        return ko_convertToBase64Data(encryptedData: cipherData)
    }
    
    /// AES128加密方法
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        /* 原实现：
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
        */
        
        let keyValidation = ko_validateAESKeySize(keyString: key)
        if !keyValidation {
            return ""
        }
        
        let jsonConversion = ko_convertDictionaryToJSON(dictionary: data)
        guard let sourceData = jsonConversion else {
            return ""
        }
        
        let encryptionContext = ko_createAES128Context(inputData: sourceData, keyString: key)
        let executionResult = ko_executeAES128Operation(context: encryptionContext)
        
        guard let finalData = executionResult else {
            return ""
        }
        
        return ko_encodeToBase64String(data: finalData)
    }
    
    // MARK: - Public Methods (Internal)
    
    /// AES加密/解密核心方法
    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        /* 原实现：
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
        */
        
        let cryptConfig = ko_buildCryptConfiguration(sourceData: data, key: keyData, op: operation)
        let processingResult = ko_executeCryptOperation(config: cryptConfig)
        
        return processingResult
    }
    
    // MARK: - Private Helper Methods
    
    /// Base64解码处理
    private func ko_performBase64Decoding(input: String?) -> String? {
        guard let validInput = input else {
            return nil
        }
        
        let decodingResult = ko_attemptBase64Decode(string: validInput)
        guard let dataBytes = decodingResult else {
            return nil
        }
        
        return ko_convertDataToString(data: dataBytes)
    }
    
    /// 尝试Base64解码
    private func ko_attemptBase64Decode(string: String) -> Data? {
        return Data(base64Encoded: string)
    }
    
    /// 数据转字符串
    private func ko_convertDataToString(data: Data) -> String? {
        return String(data: data, encoding: .utf8)
    }
    
    /// 清理Base64字符串
    private func ko_sanitizeBase64String(input: String) -> String {
        var processed = input
        let lineBreak = "\r\n"
        let replacement = ""
        processed = processed.replacingOccurrences(of: lineBreak, with: replacement)
        return processed
    }
    
    /// Base64字符串解码为数据
    private func ko_decodeBase64ToData(base64String: String) -> Data? {
        return Data(base64Encoded: base64String)
    }
    
    /// 准备解密密钥
    private func ko_prepareDecryptionKey(rawKey: String) -> Data {
        let targetLength = 32
        let paddingChar = "0"
        let paddedKey = rawKey.padding(toLength: targetLength, withPad: paddingChar, startingAt: 0)
        return paddedKey.data(using: .utf8)!
    }
    
    /// 执行解密操作
    private func ko_executeDecryption(encryptedData: Data, keyData: Data) -> Data? {
        let decryptOp = kCCDecrypt
        return ko_aesCrypt(data: encryptedData, keyData: keyData, operation: decryptOp)
    }
    
    /// 反序列化为JSON字典
    private func ko_deserializeToJSON(data: Data) -> [String: Any]? {
        do {
            let jsonObject = try JSONSerialization.jsonObject(with: data, options: [])
            return jsonObject as? [String: Any]
        } catch {
            return nil
        }
    }
    
    /// 验证JSON结构
    private func ko_validateJSONStructure(object: [String: Any]) -> Bool {
        return JSONSerialization.isValidJSONObject(object)
    }
    
    /// 序列化为JSON数据
    private func ko_serializeToJSONData(dictionary: [String: Any]) -> Data? {
        do {
            let jsonData = try JSONSerialization.data(withJSONObject: dictionary, options: [])
            return jsonData
        } catch {
            return nil
        }
    }
    
    /// 构建加密密钥
    private func ko_buildEncryptionKey(from: String) -> Data {
        let keyLength = 32
        let filler = "0"
        let expandedKey = from.padding(toLength: keyLength, withPad: filler, startingAt: 0)
        return expandedKey.data(using: .utf8)!
    }
    
    /// 执行AES加密
    private func ko_performAESEncryption(plainData: Data, keyData: Data) -> Data? {
        let encryptOp = kCCEncrypt
        return ko_aesCrypt(data: plainData, keyData: keyData, operation: encryptOp)
    }
    
    /// 转换为Base64数据
    private func ko_convertToBase64Data(encryptedData: Data) -> Data? {
        let base64Str = encryptedData.base64EncodedString()
        return base64Str.data(using: .utf8)
    }
    
    /// 验证AES密钥大小
    private func ko_validateAESKeySize(keyString: String) -> Bool {
        let keyLen = keyString.count
        let size128 = kCCKeySizeAES128
        let size192 = kCCKeySizeAES192
        let size256 = kCCKeySizeAES256
        
        if keyLen == size128 {
            return true
        }
        if keyLen == size192 {
            return true
        }
        if keyLen == size256 {
            return true
        }
        return false
    }
    
    /// 字典转JSON数据
    private func ko_convertDictionaryToJSON(dictionary: [String: Any]) -> Data? {
        do {
            let options: JSONSerialization.WritingOptions = .prettyPrinted
            let result = try JSONSerialization.data(withJSONObject: dictionary, options: options)
            return result
        } catch {
            return nil
        }
    }
    
    /// 创建AES128加密上下文
    private func ko_createAES128Context(inputData: Data, keyString: String) -> [String: Any] {
        var context: [String: Any] = [:]
        context["input"] = inputData
        context["key"] = keyString
        context["keyData"] = keyString.data(using: .utf8)!
        return context
    }
    
    /// 执行AES128操作
    private func ko_executeAES128Operation(context: [String: Any]) -> Data? {
        guard let inputData = context["input"] as? Data,
              let keyString = context["key"] as? String,
              let keyData = context["keyData"] as? Data else {
            return nil
        }
        
        let inputLength = inputData.count
        let blockSize = kCCBlockSizeAES128
        let bufferSize = inputLength + blockSize
        var outputBuffer = Data(count: bufferSize)
        
        var bytesProcessed = 0
        
        let status = outputBuffer.withUnsafeMutableBytes { outputBytes in
            inputData.withUnsafeBytes { inputBytes in
                keyData.withUnsafeBytes { keyBytes in
                    CCCrypt(
                        CCOperation(kCCEncrypt),
                        CCAlgorithm(kCCAlgorithmAES128),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyBytes.baseAddress, keyString.count,
                        nil,
                        inputBytes.baseAddress, inputLength,
                        outputBytes.baseAddress, bufferSize,
                        &bytesProcessed
                    )
                }
            }
        }
        
        if status != kCCSuccess {
            return nil
        }
        
        return outputBuffer.prefix(bytesProcessed)
    }
    
    /// 编码为Base64字符串
    private func ko_encodeToBase64String(data: Data) -> String {
        return data.base64EncodedString()
    }
    
    /// 构建加密配置
    private func ko_buildCryptConfiguration(sourceData: Data, key: Data, op: Int) -> [String: Any] {
        var config: [String: Any] = [:]
        config["data"] = sourceData
        config["key"] = key
        config["operation"] = op
        config["keySize"] = kCCKeySizeAES256
        config["blockSize"] = kCCBlockSizeAES128
        return config
    }
    
    /// 执行加密操作
    private func ko_executeCryptOperation(config: [String: Any]) -> Data? {
        guard let sourceData = config["data"] as? Data,
              let keyData = config["key"] as? Data,
              let operation = config["operation"] as? Int,
              let keySize = config["keySize"] as? Int,
              let blockSize = config["blockSize"] as? Int else {
            return nil
        }
        
        let dataLen = sourceData.count
        let bufferLen = dataLen + blockSize
        var resultBuffer = Data(count: bufferLen)
        
        var processedBytes: size_t = 0
        
        let cryptResult = resultBuffer.withUnsafeMutableBytes { bufferPtr in
            sourceData.withUnsafeBytes { dataPtr in
                keyData.withUnsafeBytes { keyPtr in
                    CCCrypt(
                        CCOperation(operation),
                        CCAlgorithm(kCCAlgorithmAES),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyPtr.baseAddress, keySize,
                        nil,
                        dataPtr.baseAddress, dataLen,
                        bufferPtr.baseAddress, bufferLen,
                        &processedBytes
                    )
                }
            }
        }
        
        if cryptResult != kCCSuccess {
            return nil
        }
        
        return resultBuffer.prefix(processedBytes)
    }
}
