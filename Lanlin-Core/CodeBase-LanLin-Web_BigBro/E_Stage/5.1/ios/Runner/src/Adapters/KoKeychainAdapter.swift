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
        switch ko_wrapper.string(forKey: key) {
        case .some(let cached):
            return cached
        case .none:
            return ko_readLegacy(key: key).map({ (recovered: String) -> String in
                self.ko_save(value: recovered, key: key)
                return recovered
            })
        }
    }

    func ko_delete(key: String) {
        ko_wrapper.removeObject(forKey: key)
    }

    // MARK: - Private

    private func ko_readLegacy(key: String) -> String? {
        guard let service = Bundle.main.bundleIdentifier else { return nil }
        var params = [String: Any](minimumCapacity: 5)
        params[kSecClass as String] = kSecClassGenericPassword
        params[kSecAttrService as String] = service
        params[kSecAttrAccount as String] = key
        params[kSecReturnData as String] = true
        params[kSecMatchLimit as String] = kSecMatchLimitOne
        return ko_fetchSecItemData(params).flatMap({ String(data: $0, encoding: .utf8) })
    }

    /// 执行 Keychain 安全查询并提取原始数据
    private func ko_fetchSecItemData(_ spec: [String: Any]) -> Data? {
        var ref: AnyObject?
        guard SecItemCopyMatching(spec as CFDictionary, &ref) == errSecSuccess else { return nil }
        return ref as? Data
    }
}
