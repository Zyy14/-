//
//  KoEncryption.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import CommonCrypto

/// 加密工具类
public class KoEncryption {

    public func ko_base64Decode(string: String?) -> String? {
        guard let string, let data = Data(base64Encoded: string) else { return nil }
        return String(data: data, encoding: .utf8)
    }

    public func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let cleanedBase64 = string.replacingOccurrences(of: "\r\n", with: "")
        guard let encryptedData = Data(base64Encoded: cleanedBase64) else { return nil }

        guard let decryptedData = ko_performCCCrypt(
            data: encryptedData,
            keyData: ko_utf8KeyDataPaddedTo32Bytes(key),
            operation: kCCDecrypt,
            keyLength: kCCKeySizeAES256,
            algorithm: CCAlgorithm(kCCAlgorithmAES)
        ) else {
            return nil
        }

        return (try? JSONSerialization.jsonObject(with: decryptedData, options: [])) as? [String: Any]
    }

    public func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard JSONSerialization.isValidJSONObject(dictionary),
              let jsonData = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else {
            return nil
        }

        guard let encryptedData = ko_performCCCrypt(
            data: jsonData,
            keyData: ko_utf8KeyDataPaddedTo32Bytes(key),
            operation: kCCEncrypt,
            keyLength: kCCKeySizeAES256,
            algorithm: CCAlgorithm(kCCAlgorithmAES)
        ) else {
            return nil
        }

        let base64String = encryptedData.base64EncodedString()
        return base64String.data(using: .utf8)
    }

    public func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        guard key.count == kCCKeySizeAES128 || key.count == kCCKeySizeAES192 || key.count == kCCKeySizeAES256 else {
            return ""
        }
        guard let inputData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else {
            return ""
        }

        let keyData = key.data(using: .utf8)!
        guard let encryptedData = ko_performCCCrypt(
            data: inputData,
            keyData: keyData,
            operation: kCCEncrypt,
            keyLength: key.count,
            algorithm: CCAlgorithm(kCCAlgorithmAES128)
        ) else {
            return ""
        }

        return encryptedData.base64EncodedString()
    }

    public func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        ko_performCCCrypt(
            data: data,
            keyData: keyData,
            operation: operation,
            keyLength: kCCKeySizeAES256,
            algorithm: CCAlgorithm(kCCAlgorithmAES)
        )
    }
}

private extension KoEncryption {

    func ko_utf8KeyDataPaddedTo32Bytes(_ key: String) -> Data {
        key.padding(toLength: 32, withPad: "0", startingAt: 0).data(using: .utf8)!
    }

    func ko_performCCCrypt(
        data: Data,
        keyData: Data,
        operation: Int,
        keyLength: Int,
        algorithm: CCAlgorithm
    ) -> Data? {
        let dataLength = data.count
        let bufferSize = dataLength + kCCBlockSizeAES128
        var buffer = Data(count: bufferSize)
        var numBytesProcessed: size_t = 0

        let cryptStatus = buffer.withUnsafeMutableBytes { bufferBytes in
            data.withUnsafeBytes { dataBytes in
                keyData.withUnsafeBytes { keyBytes in
                    CCCrypt(
                        CCOperation(operation),
                        algorithm,
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyBytes.baseAddress, keyLength,
                        nil,
                        dataBytes.baseAddress, dataLength,
                        bufferBytes.baseAddress, bufferSize,
                        &numBytesProcessed
                    )
                }
            }
        }

        guard cryptStatus == kCCSuccess else {
            return nil
        }
        return Data(buffer.prefix(numBytesProcessed))
    }
}

extension KoEncryption: KoSymmetricDecryptPort {}
