//
//  KoEncryption.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import CommonCrypto

/// 密钥准备上下文
private class KoCryptoContext: NSObject {
    var ko_keyBytes: Data = Data()
    var ko_inputData: Data = Data()
    var ko_operation: Int = 0
    var ko_keySize: Int = kCCKeySizeAES256

    /// 用指定长度填充密钥
    func ko_padKey(from source: String, targetLength: Int) {
        let padded = source.padding(toLength: targetLength, withPad: "0", startingAt: 0)
        ko_keyBytes = padded.data(using: .utf8)!
    }
}

/// 加密工具类
public class KoEncryption: NSObject {
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// Base64解码
    public func ko_base64Decode(string: String?) -> String? {
        guard let input = string else { return nil }
        guard let decoded = Data(base64Encoded: input) else { return nil }
        return String(data: decoded, encoding: .utf8)
    }
    
    /// AES解密并转换为JSON
    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let sanitized = string.replacingOccurrences(of: "\r\n", with: "")
        guard let cipherData = Data(base64Encoded: sanitized) else { return nil }

        let ctx = KoCryptoContext()
        ctx.ko_padKey(from: key, targetLength: 32)
        ctx.ko_inputData = cipherData
        ctx.ko_operation = kCCDecrypt

        guard let plainData = ko_executeCryptoContext(ctx) else { return nil }
        return ko_deserializeJSON(from: plainData)
    }
    
    /// 将字典AES加密为Base64数据
    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard let jsonData = ko_serializeToJSON(dictionary) else { return nil }

        let ctx = KoCryptoContext()
        ctx.ko_padKey(from: key, targetLength: 32)
        ctx.ko_inputData = jsonData
        ctx.ko_operation = kCCEncrypt

        guard let cipherData = ko_executeCryptoContext(ctx) else { return nil }
        let encoded = cipherData.base64EncodedString()
        return encoded.data(using: .utf8)
    }
    
    /// AES128加密方法
    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        let validSizes: [Int] = [kCCKeySizeAES128, kCCKeySizeAES192, kCCKeySizeAES256]
        guard validSizes.contains(key.count) else { return "" }

        guard let inputData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else {
            return ""
        }

        let ctx = KoCryptoContext()
        ctx.ko_keyBytes = key.data(using: .utf8)!
        ctx.ko_keySize = key.count
        ctx.ko_inputData = inputData
        ctx.ko_operation = kCCEncrypt

        return ko_performAES128Encrypt(ctx: ctx)
    }
    
    // MARK: - Public Methods (Internal)
    
    /// AES加密/解密核心方法
    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let capacity = data.count + kCCBlockSizeAES128
        var output = Data(count: capacity)
        var written: size_t = 0

        let status = output.withUnsafeMutableBytes { outPtr in
            data.withUnsafeBytes { inPtr in
                keyData.withUnsafeBytes { kPtr in
                    CCCrypt(CCOperation(operation),
                            CCAlgorithm(kCCAlgorithmAES),
                            CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                            kPtr.baseAddress, kCCKeySizeAES256,
                            nil,
                            inPtr.baseAddress, data.count,
                            outPtr.baseAddress, capacity,
                            &written)
                }
            }
        }

        guard status == kCCSuccess else { return nil }
        output.removeSubrange(written..<output.count)
        return output
    }

    // MARK: - Private Helpers

    /// 通过上下文对象执行AES运算
    private func ko_executeCryptoContext(_ ctx: KoCryptoContext) -> Data? {
        return ko_aesCrypt(data: ctx.ko_inputData, keyData: ctx.ko_keyBytes, operation: ctx.ko_operation)
    }

    /// 安全序列化字典为JSON Data
    private func ko_serializeToJSON(_ dict: [String: Any]) -> Data? {
        guard JSONSerialization.isValidJSONObject(dict) else { return nil }
        return try? JSONSerialization.data(withJSONObject: dict, options: [])
    }

    /// 反序列化Data为JSON字典
    private func ko_deserializeJSON(from data: Data) -> [String: Any]? {
        return (try? JSONSerialization.jsonObject(with: data, options: [])) as? [String: Any]
    }

    /// 执行AES128 ECB加密并返回Base64字符串
    private func ko_performAES128Encrypt(ctx: KoCryptoContext) -> String {
        let inputLength = ctx.ko_inputData.count
        let bufferSize = inputLength + kCCBlockSizeAES128
        var buffer = Data(count: bufferSize)
        var numBytesEncrypted = 0

        let cryptStatus = buffer.withUnsafeMutableBytes { bufferBytes in
            ctx.ko_inputData.withUnsafeBytes { inputBytes in
                ctx.ko_keyBytes.withUnsafeBytes { keyBytes in
                    CCCrypt(
                        CCOperation(kCCEncrypt),
                        CCAlgorithm(kCCAlgorithmAES128),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyBytes.baseAddress, ctx.ko_keySize,
                        nil,
                        inputBytes.baseAddress, inputLength,
                        bufferBytes.baseAddress, bufferSize,
                        &numBytesEncrypted
                    )
                }
            }
        }

        guard cryptStatus == kCCSuccess else { return "" }
        return buffer.prefix(numBytesEncrypted).base64EncodedString()
    }
}
