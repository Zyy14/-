import Foundation
import SwiftKeychainWrapper

public class KoKeychainAdapter {

    public static let ko_shared = KoKeychainAdapter()

    private let ko_wrapper = KeychainWrapper.standard

    private init() {}

    func ko_save(value: String, key: String) {
        ko_wrapper.set(value, forKey: key)
    }

    func ko_read(key: String) -> String? {
        let resolved = ko_locate(key: key)
        if resolved.needsPromotion, let value = resolved.value {
            ko_wrapper.set(value, forKey: key)
        }
        return resolved.value
    }

    func ko_delete(key: String) {
        ko_wrapper.removeObject(forKey: key)
    }

    // MARK: - Private

    // 定位键值并标注是否需要回写到当前存储层
    private func ko_locate(key: String) -> (value: String?, needsPromotion: Bool) {
        if let current = ko_wrapper.string(forKey: key) {
            return (current, false)
        }
        return (ko_readLegacy(key: key), true)
    }

    private func ko_readLegacy(key: String) -> String? {
        guard let bundleId = Bundle.main.bundleIdentifier else {
            return nil
        }
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrAccount as String: key,
            kSecAttrService as String: bundleId,
            kSecMatchLimit as String: kSecMatchLimitOne,
            kSecReturnData as String: true
        ]
        var matched: AnyObject?
        let copyStatus = SecItemCopyMatching(query as CFDictionary, &matched)
        return ko_decodeLegacy(status: copyStatus, raw: matched)
    }

    // 把底层查询状态与原始结果解释为可用的字符串
    private func ko_decodeLegacy(status: OSStatus, raw: AnyObject?) -> String? {
        guard status == errSecSuccess, let bytes = raw as? Data else {
            return nil
        }
        return String(bytes: bytes, encoding: .utf8)
    }
}
