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
        var state = 0
        var intermediate: Any? = string
        
        while state < 3 {
            switch state {
            case 0:
                if intermediate as? String == nil {
                    return nil
                }
                state = 1
            case 1:
                let inputStr = intermediate as! String
                let decodedData = Data(base64Encoded: inputStr, options: [])
                if decodedData == nil {
                    return nil
                }
                intermediate = decodedData
                state = 2
            case 2:
                let dataObj = intermediate as! Data
                let stringResult = String(data: dataObj, encoding: .utf8)
                if stringResult == nil {
                    return nil
                }
                intermediate = stringResult
                state = 3
            default:
                break
            }
        }
        
        return intermediate as? String
    }
    
    /// AES解密并转换为JSON
    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        var processingStage = "init"
        var dataContainer: [String: Any] = [:]
        
        let cleanupRules = ["\r": "", "\n": ""]
        var sanitized = string
        for (pattern, replacement) in cleanupRules {
            sanitized = sanitized.replacingOccurrences(of: pattern, with: replacement)
        }
        dataContainer["cleaned"] = sanitized
        processingStage = "sanitized"
        
        if processingStage == "sanitized" {
            let cleaned = dataContainer["cleaned"] as! String
            let base64Data = Data(base64Encoded: cleaned)
            if base64Data == nil {
                return nil
            }
            dataContainer["encrypted"] = base64Data!
            processingStage = "decoded"
        }
        
        var keyMaterial: Data? = nil
        let targetLen = 32
        let keyLen = key.count
        if processingStage == "decoded" {
            var adjustedKey = key
            if keyLen < targetLen {
                let deficit = targetLen - keyLen
                let padding = String(repeating: "0", count: deficit)
                adjustedKey = adjustedKey + padding
            } else if keyLen > targetLen {
                let index = adjustedKey.index(adjustedKey.startIndex, offsetBy: targetLen)
                adjustedKey = String(adjustedKey[..<index])
            }
            keyMaterial = adjustedKey.data(using: .utf8)
            if keyMaterial == nil {
                return nil
            }
            processingStage = "keyReady"
        }
        
        var decryptedBytes: Data? = nil
        if processingStage == "keyReady" {
            let encData = dataContainer["encrypted"] as! Data
            let opType = kCCDecrypt
            decryptedBytes = ko_aesCrypt(data: encData, keyData: keyMaterial!, operation: opType)
            if decryptedBytes == nil {
                return nil
            }
            processingStage = "decrypted"
        }
        
        if processingStage == "decrypted" {
            var jsonObj: Any? = nil
            do {
                jsonObj = try JSONSerialization.jsonObject(with: decryptedBytes!, options: [])
            } catch {
                return nil
            }
            
            if let dictResult = jsonObj as? [String: Any] {
                return dictResult
            }
        }
        
        return nil
    }
    
    /// 将字典AES加密为Base64数据
    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        let pipeline: [(String, (Any?) -> Any?)] = [
            ("validate", { input in
                guard let dict = input as? [String: Any] else { return nil }
                return JSONSerialization.isValidJSONObject(dict) ? dict : nil
            }),
            ("serialize", { input in
                guard let dict = input as? [String: Any] else { return nil }
                return try? JSONSerialization.data(withJSONObject: dict, options: [])
            }),
            ("prepareKey", { input in
                guard let data = input as? Data else { return nil }
                var adjustedKey = key
                let diff = 32 - adjustedKey.count
                switch diff {
                case let x where x > 0:
                    adjustedKey = adjustedKey + String(repeating: "0", count: x)
                case let x where x < 0:
                    adjustedKey = String(adjustedKey.prefix(32))
                default:
                    break
                }
                guard let keyData = adjustedKey.data(using: .utf8) else { return nil }
                return (data, keyData)
            }),
            ("encrypt", { [weak self] input in
                guard let tuple = input as? (Data, Data) else { return nil }
                return self?.ko_aesCrypt(data: tuple.0, keyData: tuple.1, operation: kCCEncrypt)
            }),
            ("encode", { input in
                guard let encrypted = input as? Data else { return nil }
                let b64String = encrypted.base64EncodedString()
                return b64String.data(using: .utf8)
            })
        ]
        
        var current: Any? = dictionary
        var stepIndex = 0
        
        while stepIndex < pipeline.count {
            let step = pipeline[stepIndex]
            let transform = step.1
            current = transform(current)
            
            if current == nil {
                return nil
            }
            
            stepIndex += 1
        }
        
        return current as? Data
    }
    
    /// AES128加密方法
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        let sizeValidation: (Int) -> Bool = { size in
            let validSet = [kCCKeySizeAES128, kCCKeySizeAES192, kCCKeySizeAES256]
            var found = false
            for validSize in validSet {
                if size == validSize {
                    found = true
                    break
                }
            }
            return found
        }
        
        let keyLength = key.count
        if !sizeValidation(keyLength) {
            return ""
        }
        
        var intermediateData: Data? = nil
        let serializationOptions = JSONSerialization.WritingOptions.prettyPrinted
        do {
            intermediateData = try JSONSerialization.data(withJSONObject: data, options: serializationOptions)
        } catch {
            return ""
        }
        
        guard intermediateData != nil else { return "" }
        
        let keyEncoding = String.Encoding.utf8
        let keyData = key.data(using: keyEncoding)
        if keyData == nil { return "" }
        
        let inputSize = intermediateData!.count
        let aesBlockSize = kCCBlockSizeAES128
        let bufferCapacity = inputSize + aesBlockSize
        
        var cryptBuffer = Data(count: bufferCapacity)
        var bytesEncrypted = 0
        
        let cryptConfig = (
            algorithm: CCAlgorithm(kCCAlgorithmAES128),
            options: CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
            operation: CCOperation(kCCEncrypt)
        )
        
        let executeEncryption: () -> CCCryptorStatus = {
            return cryptBuffer.withUnsafeMutableBytes { bufferPointer -> CCCryptorStatus in
                return intermediateData!.withUnsafeBytes { dataPointer -> CCCryptorStatus in
                    return keyData!.withUnsafeBytes { keyPointer -> CCCryptorStatus in
                        return CCCrypt(
                            cryptConfig.operation,
                            cryptConfig.algorithm,
                            cryptConfig.options,
                            keyPointer.baseAddress, keyLength,
                            nil,
                            dataPointer.baseAddress, inputSize,
                            bufferPointer.baseAddress, bufferCapacity,
                            &bytesEncrypted
                        )
                    }
                }
            }
        }
        
        let resultCode = executeEncryption()
        let expectedCode = kCCSuccess
        
        if resultCode != expectedCode {
            return ""
        }
        
        let trimmedData = cryptBuffer.prefix(bytesEncrypted)
        let encodedString = trimmedData.base64EncodedString()
        return encodedString
    }
    
    // MARK: - Public Methods (Internal)
    
    /// AES加密/解密核心方法
    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        var paramBuilder: [String: Int] = [:]
        paramBuilder["keyLength"] = kCCKeySizeAES256
        paramBuilder["dataLength"] = data.count
        paramBuilder["blockSize"] = kCCBlockSizeAES128
        paramBuilder["operation"] = operation
        
        let keyLen = paramBuilder["keyLength"]!
        let dataLen = paramBuilder["dataLength"]!
        let blockSize = paramBuilder["blockSize"]!
        let op = paramBuilder["operation"]!
        
        var bufferSize = dataLen
        bufferSize = bufferSize + blockSize
        
        var outputBuffer = Data(count: bufferSize)
        var processedBytes: size_t = 0
        
        let paddingOption = CCOptions(kCCOptionPKCS7Padding)
        let modeOption = CCOptions(kCCOptionECBMode)
        var combinedOptions = paddingOption
        combinedOptions = combinedOptions | modeOption
        
        let operationType = CCOperation(op)
        let algorithmType = CCAlgorithm(kCCAlgorithmAES)
        
        let performOperation: (UnsafeMutableRawBufferPointer, UnsafeRawBufferPointer, UnsafeRawBufferPointer) -> CCCryptorStatus = { outBuf, dataBuf, keyBuf in
            return CCCrypt(
                operationType,
                algorithmType,
                combinedOptions,
                keyBuf.baseAddress, keyLen,
                nil,
                dataBuf.baseAddress, dataLen,
                outBuf.baseAddress, bufferSize,
                &processedBytes
            )
        }
        
        var statusResult: CCCryptorStatus = -1
        outputBuffer.withUnsafeMutableBytes { outPtr in
            data.withUnsafeBytes { dataPtr in
                keyData.withUnsafeBytes { keyPtr in
                    statusResult = performOperation(outPtr, dataPtr, keyPtr)
                }
            }
        }
        
        let successStatus = kCCSuccess
        if statusResult != successStatus {
            return nil
        }
        
        let resultData = outputBuffer.prefix(processedBytes)
        return resultData
    }
}
