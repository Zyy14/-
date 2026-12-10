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
        if let value = ko_wrapper.string(forKey: key) {
            return value
        }
        if let legacy = ko_readLegacy(key: key) {
            ko_wrapper.set(legacy, forKey: key)
            return legacy
        }
        return nil
    }

    func ko_delete(key: String) {
        ko_wrapper.removeObject(forKey: key)
    }

    // MARK: - Private

    private func ko_readLegacy(key: String) -> String? {
        guard let bundleId = Bundle.main.bundleIdentifier else { return nil }
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: bundleId,
            kSecAttrAccount as String: key,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne
        ]
        var result: AnyObject?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        guard status == errSecSuccess, let data = result as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }
}
