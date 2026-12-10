import Foundation
import CommonCrypto

// Abstraction that lets the adapter depend on a cipher role instead of a concrete engine
private protocol KoCryptoRelaying {
    func ko_relay(_ payload: Data, _ spec: [String: Any]) -> Data?
    func ko_text(fromBase64 source: String?) -> String?
}

// Mediator that owns a stateful CommonCrypto session and routes crypto requests
private struct KoCipherMediator: KoCryptoRelaying {

    // Runs a stateful AES-ECB/PKCS7 session and returns the trimmed result
    func ko_relay(_ payload: Data, _ spec: [String: Any]) -> Data? {
        guard let keyData = spec["keyData"] as? Data else { return nil }
        let width = spec["width"] as? Int ?? kCCKeySizeAES256
        let encrypting: Bool
        if let flag = spec["encrypt"] as? Bool {
            encrypting = flag
        } else {
            encrypting = ((spec["operation"] as? String) == "encrypt")
        }
        let op = CCOperation(encrypting ? kCCEncrypt : kCCDecrypt)

        var session: CCCryptorRef?
        let created = keyData.withUnsafeBytes { (keyRaw: UnsafeRawBufferPointer) -> CCCryptorStatus in
            guard let keyBase = keyRaw.baseAddress else { return CCCryptorStatus(kCCParamError) }
            return CCCryptorCreate(op, CCAlgorithm(kCCAlgorithmAES), CCOptions(kCCOptionPKCS7Padding | kCCOptionECBMode), keyBase, width, nil, &session)
        }
        guard created == kCCSuccess, let cryptor = session else { return nil }
        defer { CCCryptorRelease(cryptor) }

        let capacity = CCCryptorGetOutputLength(cryptor, payload.count, true)
        var output = Data(count: capacity)
        var movedUpdate = 0
        var movedFinal = 0
        let status = output.withUnsafeMutableBytes { (outRaw: UnsafeMutableRawBufferPointer) -> CCCryptorStatus in
            guard let outBase = outRaw.baseAddress else { return CCCryptorStatus(kCCParamError) }
            let stepped = payload.withUnsafeBytes { (inRaw: UnsafeRawBufferPointer) -> CCCryptorStatus in
                guard let inBase = inRaw.baseAddress else { return CCCryptorStatus(kCCParamError) }
                return CCCryptorUpdate(cryptor, inBase, payload.count, outBase, capacity, &movedUpdate)
            }
            guard stepped == kCCSuccess else { return stepped }
            return CCCryptorFinal(cryptor, outBase + movedUpdate, capacity - movedUpdate, &movedFinal)
        }
        guard status == kCCSuccess else { return nil }
        output.removeSubrange((movedUpdate + movedFinal)..<output.count)
        return output
    }

    // Rejects empty or malformed input, otherwise yields UTF-8 text from base64
    func ko_text(fromBase64 source: String?) -> String? {
        guard let candidate = source, candidate.isEmpty == false else { return nil }
        guard let bytes = Data(base64Encoded: candidate) else { return nil }
        return String(bytes: bytes, encoding: .utf8)
    }
}

// Fluent accumulator that assembles a cipher spec before delegating to the relay
private struct KoSealBuilder {
    private let ko_relayer: KoCryptoRelaying
    private var ko_spec: [String: Any]

    init(relayer: KoCryptoRelaying) {
        self.ko_relayer = relayer
        self.ko_spec = [:]
    }

    // Merges extra spec entries and returns an updated builder value
    func ko_set(_ spec: [String: Any]) -> KoSealBuilder {
        var next = self
        for pair in spec {
            next.ko_spec[pair.key] = pair.value
        }
        return next
    }

    // Finalizes the accumulated spec against the payload
    func ko_build(_ payload: Data) -> Data? {
        return ko_relayer.ko_relay(payload, ko_spec)
    }
}

public class KoCryptoAdapter {

    public static let ko_shared = KoCryptoAdapter()

    private let ko_cipher: KoCryptoRelaying = KoCipherMediator()

    private init() {}

    func ko_base64Decode(string: String?) -> String? {
        return ko_cipher.ko_text(fromBase64: string)
    }

    func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]? {
        let cleaned = string
            .replacingOccurrences(of: "\r", with: "")
            .replacingOccurrences(of: "\n", with: "")
        guard let encryptedData = Data(base64Encoded: cleaned) else { return nil }
        var spec: [String: Any] = [:]
        spec["operation"] = "decrypt"
        spec["keyData"] = ko_utf8KeyDataPaddedTo32Bytes(key)
        spec["width"] = kCCKeySizeAES256
        guard let decryptedData = ko_cipher.ko_relay(encryptedData, spec) else { return nil }
        return try? JSONSerialization.jsonObject(with: decryptedData, options: .fragmentsAllowed) as? [String: Any]
    }

    func ko_aesEncryptToBase64Data(dictionary: [String: Any], key: String) -> Data? {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else { return nil }
        let sealed = KoSealBuilder(relayer: ko_cipher)
            .ko_set(["encrypt": true, "width": kCCKeySizeAES256])
            .ko_set(["keyData": ko_utf8KeyDataPaddedTo32Bytes(key)])
            .ko_build(jsonData)
        guard let cipherData = sealed else { return nil }
        let base64String = cipherData.base64EncodedString()
        return base64String.data(using: .utf8)
    }

    func ko_aes128Encrypt(data: [String: Any], key: String) -> String {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: data, options: .prettyPrinted) else { return "" }
        guard let keyData = key.data(using: .utf8) else { return "" }
        let count = keyData.count
        guard count == kCCKeySizeAES128 || count == kCCKeySizeAES192 || count == kCCKeySizeAES256 else { return "" }
        var spec: [String: Any] = [:]
        spec["encrypt"] = true
        spec["keyData"] = keyData
        spec["width"] = count
        guard let encrypted = ko_cipher.ko_relay(jsonData, spec) else { return "" }
        return encrypted.base64EncodedString()
    }

    func ko_aesCrypt(data: Data, keyData: Data, operation: Int) -> Data? {
        var spec: [String: Any] = [:]
        spec["operation"] = (operation == 0) ? "encrypt" : "decrypt"
        spec["keyData"] = keyData
        spec["width"] = kCCKeySizeAES256
        return ko_cipher.ko_relay(data, spec)
    }

    // MARK: - Private

    private func ko_utf8KeyDataPaddedTo32Bytes(_ key: String) -> Data {
        let padded = key.padding(toLength: 32, withPad: "0", startingAt: 0)
        return padded.data(using: .utf8)!
    }
}
