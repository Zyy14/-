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
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Private Helper Methods
    
    /// 构建基础查询字典
    private func ko_buildBaseQuery(forKey key: String) -> [String: Any] {
        var queryBuilder: [String: Any] = [:]
        let classKey = kSecClass as String
        let accountKey = kSecAttrAccount as String
        let serviceKey = kSecAttrService as String
        
        queryBuilder[classKey] = kSecClassGenericPassword
        queryBuilder[accountKey] = key
        queryBuilder[serviceKey] = Bundle.main.bundleIdentifier ?? "default.service"
        
        return queryBuilder
    }
    
    /// 执行钥匙串删除操作
    private func ko_performDeletion(query: [String: Any]) {
        let cfQuery = query as CFDictionary
        SecItemDelete(cfQuery)
    }
    
    // MARK: - Public Methods
    
    /// 保存数据到钥匙串
    public func ko_save(value: String, key: String) {
        
        
        let dataHandler: (String) -> Data = { input in
            return input.data(using: .utf8)!
        }
        
        let valueData = dataHandler(value)
        
        let baseQuery = ko_buildBaseQuery(forKey: key)
        ko_performDeletion(query: baseQuery)
        
        let saveHandler: ([String: Any], Data) -> Void = { query, data in
            var mutableQuery = query
            let valueKey = kSecValueData as String
            mutableQuery[valueKey] = data
            SecItemAdd(mutableQuery as CFDictionary, nil)
        }
        
        saveHandler(baseQuery, valueData)
    }
    
    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        
        
        var readQuery = ko_buildBaseQuery(forKey: key)
        readQuery[kSecReturnData as String] = true
        readQuery[kSecMatchLimit as String] = kSecMatchLimitOne
        
        let resultExtractor: (CFDictionary) -> Data? = { cfQuery in
            var outputRef: AnyObject?
            let operationStatus = SecItemCopyMatching(cfQuery, &outputRef)
            
            guard operationStatus == errSecSuccess else {
                return nil
            }
            return outputRef as? Data
        }
        
        let dataDecoder: (Data?) -> String? = { inputData in
            guard let validData = inputData else {
                return nil
            }
            return String(data: validData, encoding: .utf8)
        }
        
        let extractedData = resultExtractor(readQuery as CFDictionary)
        return dataDecoder(extractedData)
    }
    
    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        
        
        let deleteQuery = ko_buildBaseQuery(forKey: key)
        ko_performDeletion(query: deleteQuery)
    }
}
