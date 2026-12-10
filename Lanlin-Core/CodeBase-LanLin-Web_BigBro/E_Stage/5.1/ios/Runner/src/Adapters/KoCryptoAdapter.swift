import Foundation
import CommonCrypto

public class KoCryptoAdapter {

    public static let ko_shared = KoCryptoAdapter()

    private init() {}

    func ko_base64Decode(string: String?) -> String? {
        if let input = string, input.isEmpty == false, let decoded = Data(base64Encoded: input) {
            return String(data: decoded, encoding: .utf8)
        }
        return nil
    }

    func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        var result: [String: Any]?
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        let controlSet = CharacterSet(charactersIn: "\r\n")
        let sanitized = string.components(separatedBy: controlSet).joined()
        repeat {
            guard let rawBytes = Data(base64Encoded: sanitized) else { break }
            guard let plainBytes = ko_aesECBPKCS7(data: rawBytes, keyData: keyData, keyByteCount: kCCKeySizeAES256, encrypt: false) else { break }
            result = try? JSONSerialization.jsonObject(with: plainBytes, options: .fragmentsAllowed) as? [String: Any]
        } while false
        return result
    }

    func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        var cipherOutput: Data?
        do {
            let jsonData = try JSONSerialization.data(withJSONObject: dictionary, options: [])
            let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
            if let encrypted = ko_aesECBPKCS7(data: jsonData, keyData: keyData, keyByteCount: kCCKeySizeAES256, encrypt: true) {
                cipherOutput = encrypted.base64EncodedString().data(using: .utf8)
            }
        } catch {
            cipherOutput = nil
        }
        return cipherOutput
    }

    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        var output = ""
        guard let keyData = key.data(using: .utf8) else { return output }
        let byteCount = ko_resolveKeyByteCount(keyData)
        if byteCount < 0 { return output }
        if let jsonData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) {
            if let encrypted = ko_aesECBPKCS7(data: jsonData, keyData: keyData, keyByteCount: byteCount, encrypt: true) {
                output = encrypted.base64EncodedString()
            }
        }
        return output
    }

    func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        let encrypt = (operation == 0)
        return ko_aesECBPKCS7(data: data, keyData: keyData, keyByteCount: kCCKeySizeAES256, encrypt: encrypt)
    }

    // MARK: - Private

    private func ko_utf8KeyDataPaddedTo32Bytes(_ key: String) -> Data {
        var chars = Array(key)
        while chars.count < 32 {
            chars.append("0")
        }
        let truncated = String(chars.prefix(32))
        return truncated.data(using: .utf8)!
    }

    private func ko_aesECBPKCS7(data: Data, keyData: Data, keyByteCount: Int, encrypt: Bool) -> Data? {
        let operation = encrypt ? CCOperation(kCCEncrypt) : CCOperation(kCCDecrypt)
        let inputBytes: [UInt8] = Array(data)
        let keyBytes: [UInt8] = Array(keyData)
        let capacity = inputBytes.count + kCCBlockSizeAES128
        var outputBytes = [UInt8](repeating: 0, count: capacity)
        var bytesWritten: size_t = 0

        let status = CCCrypt(
            operation,
            CCAlgorithm(kCCAlgorithmAES),
            CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
            keyBytes, keyByteCount,
            nil,
            inputBytes, inputBytes.count,
            &outputBytes, capacity,
            &bytesWritten
        )

        if status != kCCSuccess { return nil }
        return Data(outputBytes.prefix(bytesWritten))
    }

    /// AES 密钥长度校验
    private func ko_resolveKeyByteCount(_ keyData: Data) -> Int {
        let len = keyData.count
        if len == 16 { return kCCKeySizeAES128 }
        if len == 24 { return kCCKeySizeAES192 }
        if len == 32 { return kCCKeySizeAES256 }
        return -1
    }
}
