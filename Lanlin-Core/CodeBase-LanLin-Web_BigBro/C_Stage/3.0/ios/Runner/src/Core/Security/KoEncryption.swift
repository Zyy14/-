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
        if string == nil {
            return nil
        }
        
        let inputString = string!
        let decodingChain = ko_buildDecodingChain(input: inputString)
        
        if decodingChain.rawData != nil {
            return ko_finalizeDecodingChain(chain: decodingChain)
        }
        
        return nil
    }
    
    /// Build decoding chain with lazy evaluation
    private func ko_buildDecodingChain(input: String) -> (source: String, rawData: Data?) {
        let dataResult = Data(base64Encoded: input)
        return (source: input, rawData: dataResult)
    }
    
    /// Finalize decoding chain
    private func ko_finalizeDecodingChain(chain: (source: String, rawData: Data?)) -> String? {
        guard let validData = chain.rawData else {
            return nil
        }
        return String(data: validData, encoding: .utf8)
    }
    
    /// AES解密并转换为JSON
    
    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let decryptionContext: [String: Any] = [
            "rawString": string,
            "keyString": key,
            "operation": kCCDecrypt
        ]
        return ko_processDecryptionStateMachine(context: decryptionContext)
    }
    
    /// Process decryption state machine
    private func ko_processDecryptionStateMachine(context: [String: Any]) -> [String: Any]? {
        let preparedState = ko_transitionToPrepareState(context: context)
        if preparedState.status != "success" {
            return nil
        }
        
        let decodedState = ko_transitionToDecodeState(preparedData: preparedState.data!)
        if decodedState.status != "success" {
            return nil
        }
        
        let decryptedState = ko_transitionToDecryptState(encryptedData: decodedState.data!, keyData: preparedState.keyData!)
        if decryptedState.status != "success" {
            return nil
        }
        
        return ko_transitionToParseState(decryptedData: decryptedState.data!)
    }
    
    /// State: Prepare input data
    private func ko_transitionToPrepareState(context: [String: Any]) -> (status: String, data: String?, keyData: Data?) {
        let rawString = context["rawString"] as! String
        let keyString = context["keyString"] as! String
        
        let sanitizedString = ko_sanitizeBase64String(input: rawString)
        let processedKey = ko_createPaddedKeyData(keyString: keyString)
        
        return (status: "success", data: sanitizedString, keyData: processedKey)
    }
    
    /// Sanitize base64 string
    private func ko_sanitizeBase64String(input: String) -> String {
        return input.replacingOccurrences(of: "\r\n", with: "")
    }
    
    /// Create padded key data
    private func ko_createPaddedKeyData(keyString: String) -> Data {
        let paddedKey = keyString.padding(toLength: 32, withPad: "0", startingAt: 0)
        return paddedKey.data(using: .utf8)!
    }
    
    /// State: Decode base64
    private func ko_transitionToDecodeState(preparedData: String) -> (status: String, data: Data?) {
        guard let decodedData = Data(base64Encoded: preparedData) else {
            return (status: "failure", data: nil)
        }
        return (status: "success", data: decodedData)
    }
    
    /// State: Decrypt data
    private func ko_transitionToDecryptState(encryptedData: Data, keyData: Data) -> (status: String, data: Data?) {
        guard let decryptedData = ko_aesCrypt(data: encryptedData, keyData: keyData, operation: kCCDecrypt) else {
            return (status: "failure", data: nil)
        }
        return (status: "success", data: decryptedData)
    }
    
    /// State: Parse JSON
    private func ko_transitionToParseState(decryptedData: Data) -> [String: Any]? {
        return (try? JSONSerialization.jsonObject(with: decryptedData, options: [])) as? [String: Any]
    }
    
    /// 将字典AES加密为Base64数据
    
    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        let validationCheck = JSONSerialization.isValidJSONObject(dictionary)
        if !validationCheck {
            return nil
        }
        
        let serializationAttempt = try? JSONSerialization.data(withJSONObject: dictionary, options: [])
        if serializationAttempt == nil {
            return nil
        }
        
        let paddedKeyMaterial = key.padding(toLength: 32, withPad: "0", startingAt: 0)
        let keyDataRepresentation = paddedKeyMaterial.data(using: .utf8)!
        
        let cryptographicResult = ko_aesCrypt(data: serializationAttempt!, keyData: keyDataRepresentation, operation: kCCEncrypt)
        if cryptographicResult == nil {
            return nil
        }
        
        let encodedRepresentation = cryptographicResult!.base64EncodedString()
        return encodedRepresentation.data(using: .utf8)
    }
    
    /// AES128加密方法
    
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        let keyLength = key.count
        let validSizes = [kCCKeySizeAES128, kCCKeySizeAES192, kCCKeySizeAES256]
        
        var sizeMatched = false
        for allowedSize in validSizes {
            if keyLength == allowedSize {
                sizeMatched = true
                break
            }
        }
        
        if !sizeMatched {
            return ""
        }
        
        let serializationResult = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted)
        if serializationResult == nil {
            return ""
        }
        
        let inputPayload = serializationResult!
        let keyMaterial = key.data(using: .utf8)!
        
        let encryptionWorkspace = ko_setupAES128Workspace(payload: inputPayload)
        let cryptoContext: [String: Any] = [
            "workspace": encryptionWorkspace,
            "keyMaterial": keyMaterial,
            "keySize": keyLength
        ]
        let cryptoResult = ko_executeAES128Cryptography(context: cryptoContext)
        
        if cryptoResult.statusCode == kCCSuccess {
            let finalData = cryptoResult.outputBuffer.prefix(cryptoResult.processedLength)
            return finalData.base64EncodedString()
        }
        
        return ""
    }
    
    /// Setup AES128 encryption workspace
    private func ko_setupAES128Workspace(payload: Data) -> (input: Data, bufferSize: Int, buffer: Data) {
        let payloadLength = payload.count
        let requiredBufferSize = payloadLength + kCCBlockSizeAES128
        let workBuffer = Data(count: requiredBufferSize)
        
        return (input: payload, bufferSize: requiredBufferSize, buffer: workBuffer)
    }
    
    /// Execute AES128 cryptography
    private func ko_executeAES128Cryptography(context: [String: Any]) -> (statusCode: CCCryptorStatus, outputBuffer: Data, processedLength: Int) {
        let workspace = context["workspace"] as! (input: Data, bufferSize: Int, buffer: Data)
        let keyMaterial = context["keyMaterial"] as! Data
        let keySize = context["keySize"] as! Int
        
        let inputData = workspace.input
        var outputBuffer = workspace.buffer
        let bufferCapacity = workspace.bufferSize
        let dataLength = inputData.count
        
        var bytesProduced = 0
        
        let operationStatus = outputBuffer.withUnsafeMutableBytes { outputPointer in
            return inputData.withUnsafeBytes { inputPointer in
                return keyMaterial.withUnsafeBytes { keyPointer in
                    return CCCrypt(
                        CCOperation(kCCEncrypt),
                        CCAlgorithm(kCCAlgorithmAES128),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyPointer.baseAddress, keySize,
                        nil,
                        inputPointer.baseAddress, dataLength,
                        outputPointer.baseAddress, bufferCapacity,
                        &bytesProduced
                    )
                }
            }
        }
        
        return (statusCode: operationStatus, outputBuffer: outputBuffer, processedLength: bytesProduced)
    }
    
    // MARK: - Public Methods (Internal)
    
    /// AES加密/解密核心方法
    
    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let inputLength = data.count
        let allocatedBufferSize = inputLength + kCCBlockSizeAES128
        var workingBuffer = Data(count: allocatedBufferSize)
        
        var processedByteCount: size_t = 0
        let keyLengthConstant = kCCKeySizeAES256
        
        let executionStatus = workingBuffer.withUnsafeMutableBytes { bufferMemory in
            return data.withUnsafeBytes { inputMemory in
                return keyData.withUnsafeBytes { keyMemory in
                    return CCCrypt(
                        CCOperation(operation),
                        CCAlgorithm(kCCAlgorithmAES),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyMemory.baseAddress, keyLengthConstant,
                        nil,
                        inputMemory.baseAddress, inputLength,
                        bufferMemory.baseAddress, allocatedBufferSize,
                        &processedByteCount
                    )
                }
            }
        }
        
        if executionStatus != kCCSuccess {
            return nil
        }
        
        let trimmedOutput = workingBuffer.prefix(processedByteCount)
        return trimmedOutput
    }
}
