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
        let cleanedBase64 = string.replacingOccurrences(of: "\r\n", with: "")
        guard let encryptedData = Data(base64Encoded: cleanedBase64) else { return nil }

        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        guard let decryptedData = ko_aesECBPKCS7(data: encryptedData, keyData: keyData, encrypt: false) else {
            return nil
        }

        return (try? JSONSerialization.jsonObject(with: decryptedData, options: [])) as? [String: Any]
    }

    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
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
    }

    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        guard key.count == 16 || key.count == 24 || key.count == 32 else {
            return ""
        }
        guard let inputData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else {
            return ""
        }

        guard let keyData = key.data(using: .utf8) else {
            return ""
        }

        guard let encryptedData = ko_aesECBPKCS7(
            data: inputData,
            keyData: keyData,
            keyByteCount: key.count,
            encrypt: true
        ) else {
            return ""
        }

        return encryptedData.base64EncodedString()
    }

    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let encrypt = operation == Self.ko_ccOperationEncrypt
        return ko_aesECBPKCS7(
            data: data,
            keyData: keyData,
            keyByteCount: 32,
            encrypt: encrypt
        )
    }
}

private extension KoEncryption {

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
        guard keyByteCount == 16 || keyByteCount == 24 || keyByteCount == 32 else {
            return nil
        }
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
    }
}

extension KoEncryption: KoSymmetricDecryptPort {}
