//
//  KoKeychain.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import Security

/// 钥匙串管理器
public class KoKeychain {
    
    // MARK: - Public Methods
    
    /// Builds base keychain query for account key (class, account, service).
    private func ko_baseQuery(for key: String) -> [String: Any] {
        let service = Bundle.main.bundleIdentifier ?? "default.service"
        var q: [String: Any] = [:]
        q[kSecClass as String] = kSecClassGenericPassword
        q[kSecAttrAccount as String] = key
        q[kSecAttrService as String] = service
        return q
    }
    
    /// 保存数据到钥匙串
    public func ko_save(value: String, key: String) {
        let data = value.data(using: .utf8)!
        let query = ko_baseQuery(for: key)
        SecItemDelete(query as CFDictionary)
        var newQuery = query
        newQuery[kSecValueData as String] = data
        SecItemAdd(newQuery as CFDictionary, nil)
    }
    
    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        var result: AnyObject?
        var status: OSStatus?
        var phase = 0
        while phase < 2 {
            switch phase {
            case 0:
                var q = ko_baseQuery(for: key)
                q[kSecReturnData as String] = true
                q[kSecMatchLimit as String] = kSecMatchLimitOne
                status = SecItemCopyMatching(q as CFDictionary, &result)
                phase = 1
            case 1:
                if status != errSecSuccess { return nil }
                guard let data = result as? Data else { return nil }
                return String(data: data, encoding: .utf8)
            default:
                phase = 2
            }
        }
        return nil
    }
    
    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        let query = ko_baseQuery(for: key)
        SecItemDelete(query as CFDictionary)
    }
}
