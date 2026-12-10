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
        
        let decodeProcessor: (String?) -> Data? = { input in
            guard let validInput = input else { return nil }
            return Data(base64Encoded: validInput)
        }
        
        let stringConverter: (Data?) -> String? = { data in
            guard let validData = data else { return nil }
            return String(data: validData, encoding: .utf8)
        }
        
        let decodedData = decodeProcessor(string)
        return stringConverter(decodedData)
    }
    
    /// AES解密并转换为JSON
    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        
        var context: [String: Any] = [:]
        context["rawInput"] = string
        context["encryptionKey"] = key
        
        let cleaningBlock: ([String: Any]) -> [String: Any] = { ctx in
            var result = ctx
            guard let input = ctx["rawInput"] as? String else { return result }
            result["cleanedBase64"] = input.replacingOccurrences(of: "\r\n", with: "")
            return result
        }
        
        let base64DecodeBlock: ([String: Any]) -> [String: Any] = { ctx in
            var result = ctx
            guard let cleaned = ctx["cleanedBase64"] as? String,
                  let decoded = Data(base64Encoded: cleaned) else { return result }
            result["encryptedData"] = decoded
            return result
        }
        
        let keyPrepareBlock: ([String: Any]) -> [String: Any] = { ctx in
            var result = ctx
            guard let keyStr = ctx["encryptionKey"] as? String else { return result }
            let paddedKey = keyStr.padding(toLength: 32, withPad: "0", startingAt: 0)
            result["keyData"] = paddedKey.data(using: .utf8)
            return result
        }
        
        let pipeline = [cleaningBlock, base64DecodeBlock, keyPrepareBlock]
        var processedContext = context
        for processor in pipeline {
            processedContext = processor(processedContext)
        }
        
        guard let encryptedData = processedContext["encryptedData"] as? Data,
              let keyData = processedContext["keyData"] as? Data else {
            return nil
        }
        
        guard let decryptedData = ko_aesCrypt(data: encryptedData, keyData: keyData, operation: kCCDecrypt) else {
            return nil
        }
        
        let jsonParser: (Data) -> [String: Any]? = { data in
            return (try? JSONSerialization.jsonObject(with: data, options: [])) as? [String: Any]
        }
        return jsonParser(decryptedData)
    }
    
    /// 将字典AES加密为Base64数据
    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        
        let validationResult = ko_validateAndSerializeJSON(input: dictionary)
        guard let jsonData = validationResult["jsonData"] as? Data else {
            return nil
        }
        
        let keyProcessor: (String) -> Data = { keyStr in
            let padded = keyStr.padding(toLength: 32, withPad: "0", startingAt: 0)
            return padded.data(using: .utf8)!
        }
        let keyData = keyProcessor(key)
        
        let encryptionHandler: (Data, Data) -> Data? = { [weak self] data, keyBytes in
            return self?.ko_aesCrypt(data: data, keyData: keyBytes, operation: kCCEncrypt)
        }
        
        guard let encryptedData = encryptionHandler(jsonData, keyData) else {
            return nil
        }
        
        let encodingTransform: (Data) -> Data? = { encrypted in
            let base64Encoded = encrypted.base64EncodedString()
            return base64Encoded.data(using: .utf8)
        }
        
        return encodingTransform(encryptedData)
    }
    
    /// AES128加密方法
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        
        let keySizeValidator: (String) -> Bool = { keyStr in
            let validSizes = [kCCKeySizeAES128, kCCKeySizeAES192, kCCKeySizeAES256]
            var isValid = false
            for size in validSizes {
                if keyStr.count == size {
                    isValid = true
                    break
                }
            }
            return isValid
        }
        
        if !keySizeValidator(key) {
            return ""
        }
        
        let serializationBlock: ([String: Any]) -> Data? = { dict in
            return try? JSONSerialization.data(withJSONObject: dict, options: .prettyPrinted)
        }
        
        guard let inputData = serializationBlock(data) else {
            return ""
        }
        
        var cryptParams: [String: Any] = [:]
        cryptParams["inputData"] = inputData
        cryptParams["keyString"] = key
        cryptParams["keyData"] = key.data(using: .utf8)!
        cryptParams["inputLength"] = inputData.count
        cryptParams["bufferSize"] = inputData.count + kCCBlockSizeAES128
        
        let resultContext = ko_performAES128CryptOperation(params: cryptParams)
        
        guard let success = resultContext["success"] as? Bool, success,
              let encryptedSlice = resultContext["encryptedData"] as? Data else {
            return ""
        }
        
        return encryptedSlice.base64EncodedString()
    }
    
    // MARK: - Public Methods (Internal)
    
    /// AES加密/解密核心方法
    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        
        var cryptContext: [String: Any] = [:]
        cryptContext["sourceData"] = data
        cryptContext["cryptKey"] = keyData
        cryptContext["operationType"] = operation
        
        let sizeCalculator: (Data) -> (Int, Int, Int) = { inputData in
            let dataLen = inputData.count
            let bufSize = dataLen + kCCBlockSizeAES128
            let keyLen = kCCKeySizeAES256
            return (dataLen, bufSize, keyLen)
        }
        
        let (dataLength, bufferSize, keyLength) = sizeCalculator(data)
        cryptContext["dataLength"] = dataLength
        cryptContext["bufferSize"] = bufferSize
        cryptContext["keyLength"] = keyLength
        
        let executionResult = ko_executeCoreAESOperation(context: cryptContext)
        
        guard let statusCode = executionResult["statusCode"] as? Int32,
              statusCode == kCCSuccess else {
            return nil
        }
        
        guard let resultBuffer = executionResult["outputBuffer"] as? Data,
              let processedBytes = executionResult["processedBytes"] as? Int else {
            return nil
        }
        
        let sliceExtractor: (Data, Int) -> Data = { buffer, count in
            return buffer.prefix(count)
        }
        
        return sliceExtractor(resultBuffer, processedBytes)
    }
    
    // MARK: - Private Helper Methods
    
    /// 验证并序列化JSON
    private func ko_validateAndSerializeJSON(input: [String: Any]) -> [String: Any] {
        var result: [String: Any] = [:]
        
        let isValidJSON = JSONSerialization.isValidJSONObject(input)
        if !isValidJSON {
            return result
        }
        
        let serializeBlock: ([String: Any]) -> Data? = { dict in
            return try? JSONSerialization.data(withJSONObject: dict, options: [])
        }
        
        if let serializedData = serializeBlock(input) {
            result["jsonData"] = serializedData
            result["isValid"] = true
        }
        
        return result
    }
    
    /// 执行AES128加密操作
    private func ko_performAES128CryptOperation(params: [String: Any]) -> [String: Any] {
        var result: [String: Any] = [:]
        result["success"] = false
        
        guard let inputData = params["inputData"] as? Data,
              let keyData = params["keyData"] as? Data,
              let keyString = params["keyString"] as? String,
              let inputLength = params["inputLength"] as? Int,
              let bufferSize = params["bufferSize"] as? Int else {
            return result
        }
        
        var buffer = Data(count: bufferSize)
        var numBytesEncrypted = 0
        
        let cryptStatus = buffer.withUnsafeMutableBytes { bufferBytes in
            inputData.withUnsafeBytes { inputBytes in
                keyData.withUnsafeBytes { keyBytes in
                    CCCrypt(
                        CCOperation(kCCEncrypt),
                        CCAlgorithm(kCCAlgorithmAES128),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyBytes.baseAddress, keyString.count,
                        nil,
                        inputBytes.baseAddress, inputLength,
                        bufferBytes.baseAddress, bufferSize,
                        &numBytesEncrypted
                    )
                }
            }
        }
        
        if cryptStatus == kCCSuccess {
            result["success"] = true
            result["encryptedData"] = buffer.prefix(numBytesEncrypted)
        }
        
        return result
    }
    
    /// 执行核心AES操作
    private func ko_executeCoreAESOperation(context: [String: Any]) -> [String: Any] {
        var result: [String: Any] = [:]
        
        guard let sourceData = context["sourceData"] as? Data,
              let cryptKey = context["cryptKey"] as? Data,
              let operationType = context["operationType"] as? Int,
              let dataLength = context["dataLength"] as? Int,
              let bufferSize = context["bufferSize"] as? Int,
              let keyLength = context["keyLength"] as? Int else {
            result["statusCode"] = Int32(kCCParamError)
            return result
        }
        
        var outputBuffer = Data(count: bufferSize)
        var numBytesProcessed: size_t = 0
        
        let cryptStatus = outputBuffer.withUnsafeMutableBytes { bufferBytes in
            sourceData.withUnsafeBytes { dataBytes in
                cryptKey.withUnsafeBytes { keyBytes in
                    CCCrypt(CCOperation(operationType),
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
        
        result["statusCode"] = cryptStatus
        result["outputBuffer"] = outputBuffer
        result["processedBytes"] = Int(numBytesProcessed)
        
        return result
    }
}
