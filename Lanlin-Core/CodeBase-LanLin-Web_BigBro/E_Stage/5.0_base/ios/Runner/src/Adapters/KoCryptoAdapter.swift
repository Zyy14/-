import Foundation
import CommonCrypto

public class KoCryptoAdapter {

    public static let ko_shared = KoCryptoAdapter()

    private init() {}

    func ko_base64Decode(string: String?) -> String? {
        guard let string = string, !string.isEmpty else { return nil }
        guard let data = Data(base64Encoded: string) else { return nil }
        return String(data: data, encoding: .utf8)
    }

    func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let cleaned = string
            .replacingOccurrences(of: "\r", with: "")
            .replacingOccurrences(of: "\n", with: "")
        guard let encryptedData = Data(base64Encoded: cleaned) else { return nil }
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        guard let decryptedData = ko_aesECBPKCS7(data: encryptedData, keyData: keyData, keyByteCount: kCCKeySizeAES256, encrypt: false) else { return nil }
        return try? JSONSerialization.jsonObject(with: decryptedData, options: .fragmentsAllowed) as? [String: Any]
    }

    func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else { return nil }
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        guard let encryptedData = ko_aesECBPKCS7(data: jsonData, keyData: keyData, keyByteCount: kCCKeySizeAES256, encrypt: true) else { return nil }
        let base64String = encryptedData.base64EncodedString()
        return base64String.data(using: .utf8)
    }

    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else { return "" }
        guard let keyData = key.data(using: .utf8) else { return "" }
        let keyByteCount: Int
        switch keyData.count {
        case 16: keyByteCount = kCCKeySizeAES128
        case 24: keyByteCount = kCCKeySizeAES192
        case 32: keyByteCount = kCCKeySizeAES256
        default: return ""
        }
        guard let encrypted = ko_aesECBPKCS7(data: jsonData, keyData: keyData, keyByteCount: keyByteCount, encrypt: true) else { return "" }
        return encrypted.base64EncodedString()
    }

    func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let encrypt = (operation == 0)
        return ko_aesECBPKCS7(data: data, keyData: keyData, keyByteCount: kCCKeySizeAES256, encrypt: encrypt)
    }

    // MARK: - Private

    private func ko_utf8KeyDataPaddedTo32Bytes(_ key: String) -> Data {
        let padded = key.padding(toLength: 32, withPad: "0", startingAt: 0)
        return padded.data(using: .utf8)!
    }

    private func ko_aesECBPKCS7(data: Data, keyData: Data, keyByteCount: Int, encrypt: Bool) -> Data? {
        let operation = encrypt ? CCOperation(kCCEncrypt) : CCOperation(kCCDecrypt)
        let outputLength = data.count + kCCBlockSizeAES128
        var outputBuffer = Data(count: outputLength)
        var numBytesProcessed: size_t = 0

        let status = outputBuffer.withUnsafeMutableBytes { outputBytes -> CCCryptorStatus in
            data.withUnsafeBytes { inputBytes -> CCCryptorStatus in
                keyData.withUnsafeBytes { keyBytes -> CCCryptorStatus in
                    guard let outputPtr = outputBytes.baseAddress,
                          let inputPtr = inputBytes.baseAddress,
                          let keyPtr = keyBytes.baseAddress else {
                        return CCCryptorStatus(kCCParamError)
                    }
                    return CCCrypt(
                        operation,
                        CCAlgorithm(kCCAlgorithmAES),
                        CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
                        keyPtr, keyByteCount,
                        nil,
                        inputPtr, data.count,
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
