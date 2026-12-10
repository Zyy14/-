import Foundation
import CommonCrypto

/// AES-ECB 加解密上下文，封装 CCCrypt 所需的全部参数
private struct KoCryptContext {
    let operation: CCOperation
    let inputData: Data
    let keyData: Data
    let keyByteCount: Int
}

public class KoCryptoAdapter {

    public static let ko_shared = KoCryptoAdapter()

    private init() {}

    /// Base64 解码，使用 Optional flatMap 链式变换
    func ko_base64Decode(string: String?) -> String? {
        return string
            .flatMap { $0.isEmpty ? nil : $0 }
            .flatMap { Data(base64Encoded: $0) }
            .flatMap { String(data: $0, encoding: .utf8) }
    }

    /// AES-256-ECB 解密并反序列化为 JSON，拆分清洗/解密/解析三个阶段
    func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let cleaned = ko_stripLineBreaks(from: string)
        guard let encryptedData = Data(base64Encoded: cleaned) else { return nil }
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        guard let decryptedData = ko_runCrypt(KoCryptContext(
            operation: CCOperation(kCCDecrypt),
            inputData: encryptedData,
            keyData: keyData,
            keyByteCount: kCCKeySizeAES256
        )) else { return nil }
        return try? JSONSerialization.jsonObject(with: decryptedData, options: .fragmentsAllowed) as? [String: Any]
    }

    /// 字典 → JSON → AES-256-ECB 加密 → Base64 Data
    func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else { return nil }
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        guard let encryptedData = ko_runCrypt(KoCryptContext(
            operation: CCOperation(kCCEncrypt),
            inputData: jsonData,
            keyData: keyData,
            keyByteCount: kCCKeySizeAES256
        )) else { return nil }
        let base64String = encryptedData.base64EncodedString()
        return base64String.data(using: .utf8)
    }

    /// AES 加密（128/192/256 自动选择），用决策表替代 switch 分支
    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted),
              let keyData = key.data(using: .utf8) else { return "" }
        let keySizeTable: [Int: Int] = [16: kCCKeySizeAES128, 24: kCCKeySizeAES192, 32: kCCKeySizeAES256]
        guard let keyByteCount = keySizeTable[keyData.count] else { return "" }
        let ctx = KoCryptContext(
            operation: CCOperation(kCCEncrypt),
            inputData: jsonData,
            keyData: keyData,
            keyByteCount: keyByteCount
        )
        return ko_runCrypt(ctx).map { $0.base64EncodedString() } ?? ""
    }

    /// 通用加解密入口，通过上下文对象代理参数传递
    func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let ctx = KoCryptContext(
            operation: operation == 0 ? CCOperation(kCCEncrypt) : CCOperation(kCCDecrypt),
            inputData: data,
            keyData: keyData,
            keyByteCount: kCCKeySizeAES256
        )
        return ko_runCrypt(ctx)
    }

    // MARK: - Private

    /// 移除字符串中的回车换行符
    private func ko_stripLineBreaks(from string: String) -> String {
        return string
            .replacingOccurrences(of: "\r", with: "")
            .replacingOccurrences(of: "\n", with: "")
    }

    /// 将 key 补零至 32 字节
    private func ko_utf8KeyDataPaddedTo32Bytes(_ key: String) -> Data {
        let padded = key.padding(toLength: 32, withPad: "0", startingAt: 0)
        return padded.data(using: .utf8)!
    }

    /// 执行 AES-ECB-PKCS7 加解密，以上下文结构体为单一入参
    private func ko_runCrypt(_ ctx: KoCryptContext) -> Data? {
        let outputLength = ctx.inputData.count + kCCBlockSizeAES128
        var outputBuffer = Data(count: outputLength)
        var numBytesProcessed: size_t = 0

        let status = outputBuffer.withUnsafeMutableBytes { outputBytes -> CCCryptorStatus in
            ctx.inputData.withUnsafeBytes { inputBytes -> CCCryptorStatus in
                ctx.keyData.withUnsafeBytes { keyBytes -> CCCryptorStatus in
                    guard let outputPtr = outputBytes.baseAddress,
                          let inputPtr = inputBytes.baseAddress,
                          let keyPtr = keyBytes.baseAddress else {
                        return CCCryptorStatus(kCCParamError)
                    }
                    return CCCrypt(
                        ctx.operation,
                        CCAlgorithm(kCCAlgorithmAES),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyPtr, ctx.keyByteCount,
                        nil,
                        inputPtr, ctx.inputData.count,
                        outputPtr, outputLength,
                        &numBytesProcessed
                    )
                }
            }
        }

        guard status == kCCSuccess else { return nil }
        outputBuffer.removeSubrange(numBytesProcessed..<outputBuffer.count)
        return outputBuffer
    }
}
