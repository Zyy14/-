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
    public static func ko_save(value: String, key: String) {
        let payload = value.data(using: .utf8)!
        
        let baseQuery = ko_buildKeychainQuery(for: key)
        SecItemDelete(baseQuery as CFDictionary)
        
        var insertQuery = baseQuery
        insertQuery[kSecValueData as String] = payload
        
        SecItemAdd(insertQuery as CFDictionary, nil)
    }
    
    /// 从钥匙串读取数据
    public static func ko_read(key: String) -> String? {
        var searchQuery = ko_buildKeychainQuery(for: key)
        searchQuery[kSecReturnData as String] = true
        searchQuery[kSecMatchLimit as String] = kSecMatchLimitOne
        
        var resultObject: AnyObject?
        let statusCode = SecItemCopyMatching(searchQuery as CFDictionary, &resultObject)
        
        guard statusCode == errSecSuccess else { return nil }
        guard let dataResult = resultObject as? Data else { return nil }
        
        return String(data: dataResult, encoding: .utf8)
    }
    
    /// 从钥匙串删除数据
    public static func ko_delete(key: String) {
        let deleteQuery = ko_buildKeychainQuery(for: key)
        SecItemDelete(deleteQuery as CFDictionary)
    }
    
    // MARK: - Private Methods
    
    /// 构建钥匙串查询
    private static func ko_buildKeychainQuery(for key: String) -> [String: Any] {
        let serviceId = Bundle.main.bundleIdentifier ?? "default.service"
        
        var queryDict: [String: Any] = [:]
        queryDict[kSecClass as String] = kSecClassGenericPassword
        queryDict[kSecAttrAccount as String] = key
        queryDict[kSecAttrService as String] = serviceId
        
        return queryDict
    }
}
