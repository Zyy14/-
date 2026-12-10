//
//  KoKeychain.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import Security

/// 钥匙串管理器
public class KoKeychain: NSObject {
    
    private lazy var ko_serviceTag: String = {
        return Bundle.main.bundleIdentifier ?? "default.service"
    }()

    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 保存数据到钥匙串
    public func ko_save(value: String, key: String) {
        ko_delete(key: key)
        var attrs = ko_baseQuery(account: key)
        attrs[kSecValueData as String] = value.data(using: .utf8)!
        SecItemAdd(attrs as CFDictionary, nil)
    }
    
    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        var fetchQuery = ko_baseQuery(account: key)
        fetchQuery[kSecReturnData as String] = true
        fetchQuery[kSecMatchLimit as String] = kSecMatchLimitOne

        var ref: AnyObject?
        let outcome = SecItemCopyMatching(fetchQuery as CFDictionary, &ref)
        guard outcome == errSecSuccess else { return nil }
        guard let blob = ref as? Data else { return nil }
        return String(data: blob, encoding: .utf8)
    }
    
    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        SecItemDelete(ko_baseQuery(account: key) as CFDictionary)
    }

    // MARK: - Private Helpers

    /// 构造基础Keychain查询字典
    private func ko_baseQuery(account: String) -> [String: Any] {
        return [kSecClass as String: kSecClassGenericPassword,
                kSecAttrAccount as String: account,
                kSecAttrService as String: ko_serviceTag]
    }
}
