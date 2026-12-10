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

    /// D2: 将 AES 执行逻辑注入为可替换的处理单元，解耦执行层与调用层
    private let ko_cipherExecutor: KoCipherExecutor

    public init() {
        self.ko_cipherExecutor = KoCipherExecutor()
    }

    public func ko_base64Decode(string: String?) -> String? {
        guard let string, let data = Data(base64Encoded: string) else { return nil }
        return String(data: data, encoding: .utf8)
    }

    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        

        // A2: 通过分层分发调度，将"输入处理→密钥准备→执行→输出解析"各层解耦
        let layers: [(inout KoDecryptLayerState) -> Bool] = [
            ko_layerStripBase64LineBreaks,
            ko_layerDecodeBase64ToData,
            ko_layerBuildPaddedKey32,
            ko_layerRunAESDecrypt,
        ]

        var state = KoDecryptLayerState(rawInput: string, key: key)
        for layer in layers {
            guard layer(&state) else { return nil }
        }

        guard let decrypted = state.decryptedData else { return nil }
        return (try? JSONSerialization.jsonObject(with: decrypted, options: [])) as? [String: Any]
    }

    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        

        // D3: 拆分为独立职责层：验证层、序列化层、密钥层、加密层、编码层
        guard ko_isSerializableDictionary(dictionary) else { return nil }
        guard let jsonData = ko_serializeDictionary(dictionary) else { return nil }
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        guard let encryptedData = ko_cipherExecutor.ko_run(data: jsonData, keyData: keyData, keyByteCount: 32, encrypt: true) else { return nil }
        return ko_encodeBase64AsUTF8Data(encryptedData)
    }

    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        

        // A2: 将合法密钥长度校验、序列化、加密分发为策略表查询后的调度链
        let validKeySizes = [16, 24, 32]
        guard validKeySizes.contains(key.count) else { return "" }

        let encryptStrategy: ([String: Any], String) -> String? = { dict, k in
            guard let inputData = try? JSONSerialization.data(withJSONObject: dict, options: .prettyPrinted),
                  let keyData = k.data(using: .utf8) else { return nil }
            return self.ko_cipherExecutor.ko_run(data: inputData, keyData: keyData, keyByteCount: k.count, encrypt: true)
                .map { $0.base64EncodedString() }
        }

        return encryptStrategy(data, key) ?? ""
    }

    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        

        // D2: 将 operation 到 encrypt 布尔值的映射委托给注入的执行器解析，解耦判断与执行
        let operationResolver: (Int) -> Bool = { op in op == Self.ko_ccOperationEncrypt }
        return ko_cipherExecutor.ko_run(data: data, keyData: keyData, keyByteCount: 32, encrypt: operationResolver(operation))
    }
}

// MARK: - D3: 分层处理支撑结构

/// D3: 解密管道各层共享的可变状态载体
private struct KoDecryptLayerState {
    var rawInput: String
    var key: String
    var cleanedBase64: String = ""
    var encryptedData: Data? = nil
    var keyData: Data? = nil
    var decryptedData: Data? = nil
}

// MARK: - D3: 解密管道各层实现（注入到分发数组）

private extension KoEncryption {

    /// D3: 输入层 — 清洗 Base64 换行符
    func ko_layerStripBase64LineBreaks(_ state: inout KoDecryptLayerState) -> Bool {
        state.cleanedBase64 = state.rawInput.replacingOccurrences(of: "\r\n", with: "")
        return true
    }

    /// D3: 解码层 — 将清洗后字符串解码为 Data
    func ko_layerDecodeBase64ToData(_ state: inout KoDecryptLayerState) -> Bool {
        guard let data = Data(base64Encoded: state.cleanedBase64) else { return false }
        state.encryptedData = data
        return true
    }

    /// D3: 密钥层 — 构造补全到 32 字节的密钥 Data
    func ko_layerBuildPaddedKey32(_ state: inout KoDecryptLayerState) -> Bool {
        state.keyData = ko_utf8KeyDataPaddedTo32Bytes(state.key)
        return true
    }

    /// D3: 执行层 — 调用注入的执行器完成 AES 解密
    func ko_layerRunAESDecrypt(_ state: inout KoDecryptLayerState) -> Bool {
        guard let encrypted = state.encryptedData, let keyData = state.keyData else { return false }
        state.decryptedData = ko_cipherExecutor.ko_run(data: encrypted, keyData: keyData, keyByteCount: 32, encrypt: false)
        return state.decryptedData != nil
    }
}

// MARK: - 辅助工具（私有）

private extension KoEncryption {

    /// 与原实现一致：`String.padding(toLength: 32, withPad: "0", startingAt: 0)` 再 UTF-8；`CCCrypt` 仅使用前 32 字节作为 AES-256 密钥。
    func ko_utf8KeyDataPaddedTo32Bytes(_ key: String) -> Data {
        key.padding(toLength: 32, withPad: "0", startingAt: 0).data(using: .utf8)!
    }

    func ko_isSerializableDictionary(_ dict: [String: Any]) -> Bool {
        return JSONSerialization.isValidJSONObject(dict)
    }

    func ko_serializeDictionary(_ dict: [String: Any]) -> Data? {
        return try? JSONSerialization.data(withJSONObject: dict, options: [])
    }

    func ko_encodeBase64AsUTF8Data(_ data: Data) -> Data? {
        return data.base64EncodedString().data(using: .utf8)
    }
}

// MARK: - D2: 注入的 AES 执行器，解耦执行层与调用层

/// D2: 将 AES 加解密执行逻辑封装为独立单元，通过依赖注入向上提供能力
private class KoCipherExecutor {

    /// AES-256 ECB + PKCS7（配置加解密、网络包体）
    func ko_run(data: Data, keyData: Data, keyByteCount: Int, encrypt: Bool) -> Data? {
        guard [16, 24, 32].contains(keyByteCount) else { return nil }
        let keyBytes = Array(keyData.prefix(keyByteCount))
        guard keyBytes.count == keyByteCount else { return nil }
        guard let aes = try? AES(key: keyBytes, blockMode: ECB(), padding: .pkcs7) else { return nil }
        let input = Array(data)
        /// 与 `CCCrypt` 一致：按 `keyByteCount` 取密钥材料前若干字节（16 / 24 / 32）。
        let output = encrypt ? (try? aes.encrypt(input)) : (try? aes.decrypt(input))
        return output.map { Data($0) }
    }
}

extension KoEncryption: KoSymmetricDecryptPort {}
