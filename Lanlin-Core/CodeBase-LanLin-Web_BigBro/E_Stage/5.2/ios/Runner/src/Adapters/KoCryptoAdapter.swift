import Foundation
import CommonCrypto

public class KoCryptoAdapter {

    public static let ko_shared = KoCryptoAdapter()

    private init() {}

    func ko_base64Decode(string: String?) -> String? {
        var decoded: String? = nil
        repeat {
            guard let raw = string else { break }
            if raw.isEmpty { break }
            guard let binary = Data(base64Encoded: raw) else { break }
            decoded = String(data: binary, encoding: .utf8)
        } while false
        return decoded
    }

    func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        let stripped = String(string.filter { $0 != "\r" && $0 != "\n" })
        guard let raw = ko_decryptBase64Payload(stripped, keyData: keyData) else { return nil }
        return try? JSONSerialization.jsonObject(with: raw, options: .fragmentsAllowed) as? [String: Any]
    }

    func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        let jsonData: Data
        do {
            jsonData = try JSONSerialization.data(withJSONObject: dictionary, options: [])
        } catch {
            return nil
        }
        let keyData = ko_utf8KeyDataPaddedTo32Bytes(key)
        if let encrypted = ko_aesECBPKCS7(data: jsonData, keyData: keyData, keyByteCount: kCCKeySizeAES256, encrypt: true) {
            return encrypted.base64EncodedString().data(using: .utf8)
        }
        return nil
    }

    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        guard let keyData = key.data(using: .utf8) else { return "" }
        let count = keyData.count
        if count != 16 && count != 24 && count != 32 { return "" }
        guard let jsonData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else { return "" }
        guard let encrypted = ko_aesECBPKCS7(data: jsonData, keyData: keyData, keyByteCount: count, encrypt: true) else { return "" }
        return encrypted.base64EncodedString()
    }

    func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        return ko_aesECBPKCS7(data: data, keyData: keyData, keyByteCount: kCCKeySizeAES256, encrypt: operation == 0)
    }

    // MARK: - Private

    private func ko_utf8KeyDataPaddedTo32Bytes(_ key: String) -> Data {
        var chars = Array(key)
        let pad: Character = "0"
        while chars.count < 32 {
            chars.append(pad)
        }
        return String(chars.prefix(32)).data(using: .utf8)!
    }

    /// Base64解码后执行AES解密
    private func ko_decryptBase64Payload(_ payload: String, keyData: Data) -> Data? {
        guard let cipherData = Data(base64Encoded: payload) else { return nil }
        return ko_aesECBPKCS7(data: cipherData, keyData: keyData, keyByteCount: kCCKeySizeAES256, encrypt: false)
    }

    private func ko_aesECBPKCS7(data: Data, keyData: Data, keyByteCount: Int, encrypt: Bool) -> Data? {
        let operation = encrypt ? CCOperation(kCCEncrypt) : CCOperation(kCCDecrypt)
        let inputBytes = [UInt8](data)
        let keyBytes = [UInt8](keyData)
        let capacity = inputBytes.count + kCCBlockSizeAES128
        var outputBytes = [UInt8](repeating: 0, count: capacity)
        var moved: size_t = 0

        let status = CCCrypt(
            operation,
            CCAlgorithm(kCCAlgorithmAES),
            CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode),
            keyBytes, keyByteCount,
            nil,
            inputBytes, inputBytes.count,
            &outputBytes, capacity,
            &moved
        )

        if status != kCCSuccess { return nil }
        return Data(outputBytes.prefix(moved))
    }
}
