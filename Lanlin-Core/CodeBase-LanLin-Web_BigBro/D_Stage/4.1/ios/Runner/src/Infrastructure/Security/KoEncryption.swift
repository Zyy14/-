//
//  KoEncryption.swift
//  Runner
//
//  对称加密：委托 CryptoSwift，算法与原 CommonCrypto 一致（AES、ECB、PKCS7）。
//

import Foundation
import CryptoSwift

/// 加密工具类（与历史 CommonCrypto 行为对齐）
public class KoEncryption {

    /// 与 `CommonCrypto` 中 `kCCEncrypt` / `kCCDecrypt` 数值一致，供 `ko_aesCrypt` 使用。
    private static let ko_ccOperationEncrypt: Int = 0

    public func ko_base64Decode(string: String?) -> String? {
        guard let string, let data = Data(base64Encoded: string) else { return nil }
        return String(data: data, encoding: .utf8)
    }

    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        /* 原实现保留：
        let cleanedBase64 = string.replacingOccurrences(of: "\r\n", with: "")
        guard let encryptedData = Data(base64Encoded: cleanedBase64) else { return nil }
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        guard let decryptedData = ko_aesECBPKCS7(data: encryptedData, keyData: keyData, encrypt: false) else {
            return nil
        }
        return (try? JSONSerialization.jsonObject(with: decryptedData, options: [])) as? [String: Any]
        */
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        return ko_sanitizedBase64Data(from: string)
            .flatMap { ko_aesECBPKCS7(data: $0, keyData: keyData, encrypt: false) }
            .flatMap { (try? JSONSerialization.jsonObject(with: $0, options: [])) as? [String: Any] }
    }

    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        /* 原实现保留：
        guard JSONSerialization.isValidJSONObject(dictionary),
              let jsonData = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else {
            return nil
        }
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        guard let encryptedData = ko_aesECBPKCS7(data: jsonData, keyData: keyData, encrypt: true) else {
            return nil
        }
        let base64String = encryptedData.base64EncodedString()
        return base64String.data(using: .utf8)
        */
        let ctx = KoEncryptContext(dictionary: dictionary, key: key)
        return ko_buildEncryptPipeline(ctx)
    }

    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        /* 原实现保留：
        guard key.count == 16 || key.count == 24 || key.count == 32 else { return "" }
        guard let inputData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else { return "" }
        guard let keyData = key.data(using: .utf8) else { return "" }
        guard let encryptedData = ko_aesECBPKCS7(data: inputData, keyData: keyData, keyByteCount: key.count, encrypt: true) else { return "" }
        return encryptedData.base64EncodedString()
        */
        let validKeySizes = [16, 24, 32]
        guard validKeySizes.contains(key.count) else { return "" }

        let stages: [(String) -> String?] = [
            { [self] _ -> String? in
                guard let inputData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted),
                      let keyData = key.data(using: .utf8),
                      let encrypted = self.ko_aesECBPKCS7(data: inputData, keyData: keyData, keyByteCount: key.count, encrypt: true) else {
                    return nil
                }
                return encrypted.base64EncodedString()
            }
        ]

        return stages.compactMap { $0(key) }.first ?? ""
    }

    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        /* 原实现保留：
        let encrypt = operation == Self.ko_ccOperationEncrypt
        return ko_aesECBPKCS7(data: data, keyData: keyData, keyByteCount: 32, encrypt: encrypt)
        */
        let operationTable: [Int: Bool] = [Self.ko_ccOperationEncrypt: true]
        let shouldEncrypt = operationTable[operation] ?? false
        return ko_aesECBPKCS7(data: data, keyData: keyData, keyByteCount: 32, encrypt: shouldEncrypt)
    }
}

// MARK: - 加密上下文

private struct KoEncryptContext {
    let dictionary: [String: Any]
    let key: String
}

private extension KoEncryption {

    /// 将 Base64 字符串去除换行后解码为 Data
    func ko_sanitizedBase64Data(from string: String) -> Data? {
        Data(base64Encoded: string.replacingOccurrences(of: "\r\n", with: ""))
    }

    /// 基于上下文对象执行字典→JSON→AES加密→Base64的完整管道
    func ko_buildEncryptPipeline(_ ctx: KoEncryptContext) -> Data? {
        guard JSONSerialization.isValidJSONObject(ctx.dictionary),
              let jsonData = try? JSONSerialization.data(withJSONObject: ctx.dictionary, options: []) else {
            return nil
        }
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(ctx.key)
        return ko_aesECBPKCS7(data: jsonData, keyData: keyData, encrypt: true)
            .map { $0.base64EncodedString() }
            .flatMap { $0.data(using: .utf8) }
    }

    /// 与原实现一致：`String.padding(toLength: 32, withPad: "0", startingAt: 0)` 再 UTF-8；`CCCrypt` 仅使用前 32 字节作为 AES-256 密钥。
    func ko_utf8KeyDataPaddedTo32Bytes(_ key: String) -> Data {
        key.padding(toLength: 32, withPad: "0", startingAt: 0).data(using: .utf8)!
    }

    /// AES-256 ECB + PKCS7（配置加解密、网络包体）
    func ko_aesECBPKCS7(data: Data, keyData: Data, encrypt: Bool) -> Data? {
        ko_aesECBPKCS7(data: data, keyData: keyData, keyByteCount: 32, encrypt: encrypt)
    }

    /// 与 `CCCrypt` 一致：按 `keyByteCount` 取密钥材料前若干字节（16 / 24 / 32）。
    func ko_aesECBPKCS7(data: Data, keyData: Data, keyByteCount: Int, encrypt: Bool) -> Data? {
        /* 原实现保留：
        guard keyByteCount == 16 || keyByteCount == 24 || keyByteCount == 32 else { return nil }
        let keyBytes = Array(keyData.prefix(keyByteCount))
        guard keyBytes.count == keyByteCount else { return nil }
        guard let aes = try? AES(key: keyBytes, blockMode: ECB(), padding: .pkcs7) else { return nil }
        let input = Array(data)
        let output: [UInt8]?
        if encrypt {
            output = try? aes.encrypt(input)
        } else {
            output = try? aes.decrypt(input)
        }
        guard let bytes = output else { return nil }
        return Data(bytes)
        */
        let keyBytes = Array(keyData.prefix(keyByteCount))
        guard [16, 24, 32].contains(keyByteCount), keyBytes.count == keyByteCount else { return nil }

        return (try? AES(key: keyBytes, blockMode: ECB(), padding: .pkcs7)).flatMap { aes in
            let input = Array(data)
            let crypt: () throws -> [UInt8] = encrypt ? { try aes.encrypt(input) } : { try aes.decrypt(input) }
            return (try? crypt()).map { Data($0) }
        }
    }
}

extension KoEncryption: KoSymmetricDecryptPort {}
