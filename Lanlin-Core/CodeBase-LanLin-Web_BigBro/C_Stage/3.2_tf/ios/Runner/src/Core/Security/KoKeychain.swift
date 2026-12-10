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
    
    /// 保存数据到钥匙串
    public func ko_save(value: String, key: String) {
        let data = value.data(using: .utf8)!
        let query = ko_commonQuery(key: key)
        SecItemDelete(query as CFDictionary)
        var newQuery = Dictionary<String, Any>()
        for (k, v) in query { newQuery[k] = v }
        newQuery[kSecValueData as String] = data
        SecItemAdd(newQuery as CFDictionary, nil)
    }
    
    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        let query = ko_readQuery(key: key)
        var result: AnyObject?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        return ko_parseReadResult(status: status, result: result)
    }
    
    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        let query = ko_commonQuery(key: key)
        SecItemDelete(query as CFDictionary)
    }
    
    private func ko_commonQuery(key: String) -> [String: Any] {
        var q = Dictionary<String, Any>()
        q[kSecClass as String] = kSecClassGenericPassword
        q[kSecAttrAccount as String] = key
        var svc = "default.service"
        if let b = Bundle.main.bundleIdentifier { svc = b }
        q[kSecAttrService as String] = svc
        return q
    }
    
    private func ko_readQuery(key: String) -> [String: Any] {
        var q = Dictionary<String, Any>()
        for (k, v) in ko_commonQuery(key: key) { q[k] = v }
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        return q
    }
    
    private func ko_parseReadResult(status: OSStatus, result: AnyObject?) -> String? {
        if status != errSecSuccess { return nil }
        guard let data = result as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }
}
