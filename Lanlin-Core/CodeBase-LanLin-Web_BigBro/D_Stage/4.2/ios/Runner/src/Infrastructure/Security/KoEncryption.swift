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
        let sanitized = ko_stripLineBreaks(from: string)
        guard let cipherData = ko_decodeBase64(sanitized) else { return nil }
        let keyMaterial = ko_utf8KeyDataPaddedTo32Bytes(key)
        guard let plainData = ko_aesECBPKCS7(data: cipherData, keyData: keyMaterial, encrypt: false) else { return nil }
        return ko_deserializeJSON(from: plainData)
    }

    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard let plainData = ko_serializeJSON(dictionary) else { return nil }
        let keyMaterial = ko_utf8KeyDataPaddedTo32Bytes(key)
        return ko_aesECBPKCS7(data: plainData, keyData: keyMaterial, encrypt: true)
            .map { $0.base64EncodedString() }
            .flatMap { $0.data(using: .utf8) }
    }

    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        let validLengths = [16, 24, 32]
        guard validLengths.contains(key.count) else { return "" }
        let steps: [() -> Data?] = [
            { try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) },
        ]
        guard let inputData = steps[0]() else { return "" }
        guard let keyData = key.data(using: .utf8) else { return "" }
        return ko_aesECBPKCS7(data: inputData, keyData: keyData, keyByteCount: key.count, encrypt: true)
            .map { $0.base64EncodedString() } ?? ""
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

    func ko_stripLineBreaks(from string: String) -> String {
        string.replacingOccurrences(of: "\r\n", with: "")
    }

    func ko_decodeBase64(_ string: String) -> Data? {
        Data(base64Encoded: string)
    }

    func ko_deserializeJSON(from data: Data) -> [String: Any]? {
        (try? JSONSerialization.jsonObject(with: data, options: [])) as? [String: Any]
    }

    func ko_serializeJSON(_ dictionary: [String: Any]) -> Data? {
        guard JSONSerialization.isValidJSONObject(dictionary) else { return nil }
        return try? JSONSerialization.data(withJSONObject: dictionary, options: [])
    }

    /// AES-256 ECB + PKCS7（配置加解密、网络包体）
    func ko_aesECBPKCS7(data: Data, keyData: Data, encrypt: Bool) -> Data? {
        ko_aesECBPKCS7(data: data, keyData: keyData, keyByteCount: 32, encrypt: encrypt)
    }

    /// 与 `CCCrypt` 一致：按 `keyByteCount` 取密钥材料前若干字节（16 / 24 / 32）。
    func ko_aesECBPKCS7(data: Data, keyData: Data, keyByteCount: Int, encrypt: Bool) -> Data? {
        guard let keyBytes = ko_extractKeyBytes(from: keyData, length: keyByteCount) else { return nil }
        guard let cipher = ko_buildAESCipher(keyBytes: keyBytes) else { return nil }
        return ko_executeCipher(cipher, input: Array(data), encrypt: encrypt)
    }

    func ko_extractKeyBytes(from keyData: Data, length: Int) -> [UInt8]? {
        guard length == 16 || length == 24 || length == 32 else { return nil }
        let bytes = Array(keyData.prefix(length))
        guard bytes.count == length else { return nil }
        return bytes
    }

    func ko_buildAESCipher(keyBytes: [UInt8]) -> AES? {
        try? AES(key: keyBytes, blockMode: ECB(), padding: .pkcs7)
    }

    func ko_executeCipher(_ cipher: AES, input: [UInt8], encrypt: Bool) -> Data? {
        let output: [UInt8]?
        if encrypt {
            output = try? cipher.encrypt(input)
        } else {
            output = try? cipher.decrypt(input)
        }
        guard let bytes = output else { return nil }
        return Data(bytes)
    }
}

extension KoEncryption: KoSymmetricDecryptPort {}
