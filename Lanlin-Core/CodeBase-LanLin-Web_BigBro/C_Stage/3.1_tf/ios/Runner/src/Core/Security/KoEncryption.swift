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
    
    private var ko_cryptContext: [String: Any] = [:]
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// Base64解码
    public func ko_base64Decode(string: String?) -> String? {
        let decodeProcessor: (String) -> String? = { [weak self] input in
            guard self != nil else { return nil }
            var processedResult: String? = nil
            let decodingBlock: () -> Void = {
                guard let rawData = Data(base64Encoded: input) else { return }
                processedResult = String(data: rawData, encoding: .utf8)
            }
            decodingBlock()
            return processedResult
        }
        
        guard let inputString = string else { return nil }
        return decodeProcessor(inputString)
    }
    
    /// AES解密并转换为JSON
    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        var pipelineContext: [String: Any] = [:]
        pipelineContext["raw_input"] = string
        pipelineContext["secret_key"] = key
        pipelineContext["stage"] = "init"
        
        let cleaningStage: ([String: Any]) -> [String: Any]? = { ctx in
            guard let rawStr = ctx["raw_input"] as? String else { return nil }
            var result = ctx
            let cleaned = rawStr.replacingOccurrences(of: "\r\n", with: "")
            result["cleaned_base64"] = cleaned
            result["stage"] = "cleaned"
            return result
        }
        
        let base64DecodeStage: ([String: Any]) -> [String: Any]? = { ctx in
            guard let b64Str = ctx["cleaned_base64"] as? String else { return nil }
            guard let decodedData = Data(base64Encoded: b64Str) else { return nil }
            var result = ctx
            result["encrypted_data"] = decodedData
            result["stage"] = "base64_decoded"
            return result
        }
        
        let keyPrepareStage: ([String: Any]) -> [String: Any]? = { ctx in
            guard let secretKey = ctx["secret_key"] as? String else { return nil }
            var result = ctx
            let paddedKey = secretKey.padding(toLength: 32, withPad: "0", startingAt: 0)
            result["prepared_key"] = paddedKey.data(using: .utf8)
            result["stage"] = "key_prepared"
            return result
        }
        
        guard var ctx = cleaningStage(pipelineContext) else { return nil }
        guard let ctx2 = base64DecodeStage(ctx) else { return nil }
        ctx = ctx2
        guard let ctx3 = keyPrepareStage(ctx) else { return nil }
        ctx = ctx3
        
        guard let encData = ctx["encrypted_data"] as? Data,
              let keyData = ctx["prepared_key"] as? Data else { return nil }
        
        guard let decryptedData = ko_aesCrypt(data: encData, keyData: keyData, operation: kCCDecrypt) else {
            return nil
        }
        
        let jsonParseHandler: (Data) -> [String: Any]? = { data in
            return (try? JSONSerialization.jsonObject(with: data, options: [])) as? [String: Any]
        }
        
        return jsonParseHandler(decryptedData)
    }
    
    /// 将字典AES加密为Base64数据
    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        let validationHandler: ([String: Any]) -> Bool = { dict in
            return JSONSerialization.isValidJSONObject(dict)
        }
        
        guard validationHandler(dictionary) else { return nil }
        
        var builderState: [String: Any] = [:]
        builderState["source_dict"] = dictionary
        builderState["encryption_key"] = key
        
        let serializationPhase: () -> Data? = {
            guard let dict = builderState["source_dict"] as? [String: Any] else { return nil }
            return try? JSONSerialization.data(withJSONObject: dict, options: [])
        }
        
        guard let jsonData = serializationPhase() else { return nil }
        builderState["json_data"] = jsonData
        
        let keyTransformPhase: () -> Data? = {
            guard let secretKey = builderState["encryption_key"] as? String else { return nil }
            let normalizedKey = secretKey.padding(toLength: 32, withPad: "0", startingAt: 0)
            return normalizedKey.data(using: .utf8)
        }
        
        guard let preparedKeyData = keyTransformPhase() else { return nil }
        
        let encryptionPhase: (Data, Data) -> Data? = { [weak self] sourceData, keyBytes in
            return self?.ko_aesCrypt(data: sourceData, keyData: keyBytes, operation: kCCEncrypt)
        }
        
        guard let encryptedResult = encryptionPhase(jsonData, preparedKeyData) else { return nil }
        
        let encodingPhase: (Data) -> Data? = { encrypted in
            let b64Representation = encrypted.base64EncodedString()
            return b64Representation.data(using: .utf8)
        }
        
        return encodingPhase(encryptedResult)
    }
    
    /// AES128加密方法
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        let keySizeValidator: (String) -> Bool = { secretKey in
            let keyLen = secretKey.count
            let validSizes = [kCCKeySizeAES128, kCCKeySizeAES192, kCCKeySizeAES256]
            var isValid = false
            for size in validSizes {
                if keyLen == size {
                    isValid = true
                    break
                }
            }
            return isValid
        }
        
        guard keySizeValidator(key) else { return "" }
        
        var cryptParams: [String: Any] = [:]
        cryptParams["payload"] = data
        cryptParams["secret"] = key
        
        let jsonSerializer: ([String: Any]) -> Data? = { payload in
            return try? JSONSerialization.data(withJSONObject: payload, options: .prettyPrinted)
        }
        
        guard let serializedInput = jsonSerializer(data) else { return "" }
        
        let cryptExecutor: (Data, String) -> (status: Int32, output: Data, processed: Int) = { inputData, secretKey in
            let keyBytes = secretKey.data(using: .utf8)!
            let sourceLength = inputData.count
            let allocSize = sourceLength + kCCBlockSizeAES128
            var outputBuffer = Data(count: allocSize)
            var bytesWritten = 0
            
            let resultStatus = outputBuffer.withUnsafeMutableBytes { outPtr in
                inputData.withUnsafeBytes { inPtr in
                    keyBytes.withUnsafeBytes { keyPtr in
                        CCCrypt(
                            CCOperation(kCCEncrypt),
                            CCAlgorithm(kCCAlgorithmAES128),
                            CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                            keyPtr.baseAddress, secretKey.count,
                            nil,
                            inPtr.baseAddress, sourceLength,
                            outPtr.baseAddress, allocSize,
                            &bytesWritten
                        )
                    }
                }
            }
            return (resultStatus, outputBuffer, bytesWritten)
        }
        
        let cryptResult = cryptExecutor(serializedInput, key)
        
        guard cryptResult.status == kCCSuccess else { return "" }
        
        let finalEncoder: (Data, Int) -> String = { buffer, length in
            let trimmedData = buffer.prefix(length)
            return trimmedData.base64EncodedString()
        }
        
        return finalEncoder(cryptResult.output, cryptResult.processed)
    }
    
    // MARK: - Public Methods (Internal)
    
    /// AES加密/解密核心方法
    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        ko_cryptContext = [:]
        ko_cryptContext["source_data"] = data
        ko_cryptContext["key_bytes"] = keyData
        ko_cryptContext["operation_type"] = operation
        ko_cryptContext["key_size"] = kCCKeySizeAES256
        
        let bufferAllocationHandler: ([String: Any]) -> Data? = { ctx in
            guard let sourceData = ctx["source_data"] as? Data else { return nil }
            let requiredSize = sourceData.count + kCCBlockSizeAES128
            return Data(count: requiredSize)
        }
        
        guard var workBuffer = bufferAllocationHandler(ko_cryptContext) else { return nil }
        
        var processedByteCount: size_t = 0
        
        let cryptographicProcessor: (inout Data, inout size_t) -> Int32 = { [self] outputBuffer, bytesOut in
            guard let srcData = ko_cryptContext["source_data"] as? Data,
                  let keyBytes = ko_cryptContext["key_bytes"] as? Data,
                  let opType = ko_cryptContext["operation_type"] as? Int,
                  let keySize = ko_cryptContext["key_size"] as? Int else {
                return Int32(kCCParamError)
            }
            
            let srcLength = srcData.count
            let bufferCapacity = outputBuffer.count
            
            let status = outputBuffer.withUnsafeMutableBytes { outPtr in
                srcData.withUnsafeBytes { srcPtr in
                    keyBytes.withUnsafeBytes { keyPtr in
                        CCCrypt(CCOperation(opType),
                                CCAlgorithm(kCCAlgorithmAES),
                                CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                                keyPtr.baseAddress, keySize,
                                nil,
                                srcPtr.baseAddress, srcLength,
                                outPtr.baseAddress, bufferCapacity,
                                &bytesOut)
                    }
                }
            }
            return status
        }
        
        let operationStatus = cryptographicProcessor(&workBuffer, &processedByteCount)
        
        let resultExtractor: (Int32, Data, size_t) -> Data? = { status, buffer, count in
            guard status == kCCSuccess else { return nil }
            return buffer.prefix(count)
        }
        
        return resultExtractor(operationStatus, workBuffer, processedByteCount)
    }
}
