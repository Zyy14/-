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

    /// operation 整数值到加密方向的映射表（0 = 加密，与 kCCEncrypt 对齐）
    private let ko_operationTable: [Int: Bool] = [0: true]

    public func ko_base64Decode(string: String?) -> String? {
        let result = string.flatMap { Data(base64Encoded: $0) }
            .flatMap { String(data: $0, encoding: .utf8) }
        return result
    }

    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let carrier = KoAESCarrier(
            rawData: Data(base64Encoded: string.replacingOccurrences(of: "\r\n", with: "")) ?? Data(),
            keyData: ko_utf8KeyDataPaddedTo32Bytes(key),
            keyByteCount: 32
        )
        guard carrier.rawData.count > 0 else { return nil }
        return ko_runAES(carrier: carrier, encrypt: false)
            .flatMap { try? JSONSerialization.jsonObject(with: $0, options: []) as? [String: Any] }
    }

    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard JSONSerialization.isValidJSONObject(dictionary) else { return nil }
        let jsonData = (try? JSONSerialization.data(withJSONObject: dictionary, options: [])) ?? Data()
        guard jsonData.count > 0 else { return nil }

        let carrier = KoAESCarrier(
            rawData: jsonData,
            keyData: ko_utf8KeyDataPaddedTo32Bytes(key),
            keyByteCount: 32
        )
        return ko_runAES(carrier: carrier, encrypt: true)
            .flatMap { $0.base64EncodedString().data(using: .utf8) }
    }

    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        let validKeySizes = [16, 24, 32]
        guard validKeySizes.contains(key.count) else { return "" }

        let components: (inputData: Data?, keyData: Data?) = (
            try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted),
            key.data(using: .utf8)
        )
        guard let inputData = components.inputData, let keyData = components.keyData else { return "" }

        let carrier = KoAESCarrier(rawData: inputData, keyData: keyData, keyByteCount: key.count)
        return ko_runAES(carrier: carrier, encrypt: true)
            .map { $0.base64EncodedString() } ?? ""
    }

    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let shouldEncrypt = ko_operationTable[operation] ?? false
        let carrier = KoAESCarrier(rawData: data, keyData: keyData, keyByteCount: 32)
        return ko_runAES(carrier: carrier, encrypt: shouldEncrypt)
    }
}

/// AES 执行载体，聚合原材料与密钥描述
private struct KoAESCarrier {
    let rawData: Data
    let keyData: Data
    let keyByteCount: Int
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

    /// 通过 KoAESCarrier 适配器分发至核心 AES 执行
    func ko_runAES(carrier: KoAESCarrier, encrypt: Bool) -> Data? {
        ko_aesECBPKCS7(
            data: carrier.rawData,
            keyData: carrier.keyData,
            keyByteCount: carrier.keyByteCount,
            encrypt: encrypt
        )
    }
}

extension KoEncryption: KoSymmetricDecryptPort {}
