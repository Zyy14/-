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
        return ko_base64ToEncryptedData(string)
            .flatMap { ko_aesECBPKCS7(data: $0, keyData: ko_utf8KeyDataPaddedTo32Bytes(key), encrypt: false) }
            .flatMap { (try? JSONSerialization.jsonObject(with: $0, options: [])) as? [String: Any] }
    }

    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        let steps: [(Any?) -> Any?] = [
            { _ in JSONSerialization.isValidJSONObject(dictionary) ? (try? JSONSerialization.data(withJSONObject: dictionary, options: [])) : nil },
            { raw in (raw as? Data).flatMap { self.ko_aesECBPKCS7(data: $0, keyData: self.ko_utf8KeyDataPaddedTo32Bytes(key), encrypt: true) } },
            { raw in (raw as? Data).map { $0.base64EncodedString() } },
            { raw in (raw as? String).flatMap { $0.data(using: .utf8) } }
        ]
        return steps.reduce(Optional<Any>.some(()) as Any?) { $1($0) } as? Data
    }

    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        guard ko_isValidAESKeyLength(key.count) else { return "" }
        let serialized = ko_serializeDictionary(data, options: .prettyPrinted)
        guard let inputData = serialized, let keyData = key.data(using: .utf8) else { return "" }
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

    /// AES-256 ECB + PKCS7（配置加解密、网络包体）
    func ko_aesECBPKCS7(data: Data, keyData: Data, encrypt: Bool) -> Data? {
        ko_aesECBPKCS7(data: data, keyData: keyData, keyByteCount: 32, encrypt: encrypt)
    }

    /// 与 `CCCrypt` 一致：按 `keyByteCount` 取密钥材料前若干字节（16 / 24 / 32）。
    func ko_aesECBPKCS7(data: Data, keyData: Data, keyByteCount: Int, encrypt: Bool) -> Data? {
        guard ko_isValidAESKeyLength(keyByteCount) else { return nil }
        let keyBytes = Array(keyData.prefix(keyByteCount))
        guard keyBytes.count == keyByteCount else { return nil }
        return ko_buildAESCipher(keyBytes: keyBytes)
            .flatMap { ko_runCipher($0, input: Array(data), encrypt: encrypt) }
            .map { Data($0) }
    }

    func ko_isValidAESKeyLength(_ length: Int) -> Bool {
        length == 16 || length == 24 || length == 32
    }

    func ko_buildAESCipher(keyBytes: [UInt8]) -> AES? {
        try? AES(key: keyBytes, blockMode: ECB(), padding: .pkcs7)
    }

    func ko_runCipher(_ cipher: AES, input: [UInt8], encrypt: Bool) -> [UInt8]? {
        encrypt ? (try? cipher.encrypt(input)) : (try? cipher.decrypt(input))
    }

    func ko_base64ToEncryptedData(_ string: String) -> Data? {
        Data(base64Encoded: string.replacingOccurrences(of: "\r\n", with: ""))
    }

    func ko_serializeDictionary(_ dict: [String: Any], options: JSONSerialization.WritingOptions) -> Data? {
        try? JSONSerialization.data(withJSONObject: dict, options: options)
    }
}

extension KoEncryption: KoSymmetricDecryptPort {}
