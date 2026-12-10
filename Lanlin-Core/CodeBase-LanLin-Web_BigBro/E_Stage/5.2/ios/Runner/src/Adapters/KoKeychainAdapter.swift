import Foundation
import SwiftKeychainWrapper

public class KoKeychainAdapter {

    public static let ko_shared = KoKeychainAdapter()

    private let ko_wrapper = KeychainWrapper.standard

    private init() {}

    func ko_save(value: String, key: String) {
        ko_store(entry: [key: value])
    }

    func ko_read(key: String) -> String? {
        switch ko_wrapper.string(forKey: key) {
        case let cached?:
            return cached
        default:
            guard let recovered = ko_readLegacy(key: key) else { return nil }
            ko_store(entry: [key: recovered])
            return recovered
        }
    }

    func ko_delete(key: String) {
        ko_wrapper.removeObject(forKey: key)
    }

    // MARK: - Private

    // Persist each key/value pair from the given map into the keychain wrapper.
    private func ko_store(entry: [String: String]) {
        for pair in entry {
            ko_wrapper.set(pair.value, forKey: pair.key)
        }
    }

    private func ko_readLegacy(key: String) -> String? {
        guard let bundleId = Bundle.main.bundleIdentifier else { return nil }
        var query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne
        ]
        query[kSecAttrService as String] = bundleId
        query[kSecAttrAccount as String] = key
        var container: AnyObject?
        guard SecItemCopyMatching(query as CFDictionary, &container) == errSecSuccess else {
            return nil
        }
        return (container as? Data).flatMap { String(data: $0, encoding: .utf8) }
    }
}
