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
    
    private var ko_operationContext: [String: Any] = [:]
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 保存数据到钥匙串
    public func ko_save(value: String, key: String) {
        ko_operationContext = [:]
        ko_operationContext["target_key"] = key
        ko_operationContext["payload_value"] = value
        
        let dataTransformer: (String) -> Data = { input in
            return input.data(using: .utf8)!
        }
        
        let encodedPayload = dataTransformer(value)
        
        let queryBuilder: (String) -> [String: Any] = { accountKey in
            var baseQuery: [String: Any] = [:]
            baseQuery[kSecClass as String] = kSecClassGenericPassword
            baseQuery[kSecAttrAccount as String] = accountKey
            let serviceId = Bundle.main.bundleIdentifier ?? "default.service"
            baseQuery[kSecAttrService as String] = serviceId
            return baseQuery
        }
        
        let baseQueryDict = queryBuilder(key)
        
        let deletionHandler: ([String: Any]) -> Void = { query in
            SecItemDelete(query as CFDictionary)
        }
        
        deletionHandler(baseQueryDict)
        
        let insertionHandler: ([String: Any], Data) -> Void = { baseQuery, dataValue in
            var insertQuery = baseQuery
            insertQuery[kSecValueData as String] = dataValue
            SecItemAdd(insertQuery as CFDictionary, nil)
        }
        
        insertionHandler(baseQueryDict, encodedPayload)
    }
    
    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        var readPipeline: [String: Any] = [:]
        readPipeline["account_identifier"] = key
        
        let queryConstructor: ([String: Any]) -> [String: Any] = { ctx in
            guard let accountId = ctx["account_identifier"] as? String else { return [:] }
            var searchQuery: [String: Any] = [:]
            searchQuery[kSecClass as String] = kSecClassGenericPassword
            searchQuery[kSecAttrAccount as String] = accountId
            let bundleService = Bundle.main.bundleIdentifier ?? "default.service"
            searchQuery[kSecAttrService as String] = bundleService
            searchQuery[kSecReturnData as String] = true
            searchQuery[kSecMatchLimit as String] = kSecMatchLimitOne
            return searchQuery
        }
        
        let searchParams = queryConstructor(readPipeline)
        
        let fetchExecutor: ([String: Any]) -> (status: OSStatus, data: AnyObject?) = { query in
            var fetchResult: AnyObject?
            let opStatus = SecItemCopyMatching(query as CFDictionary, &fetchResult)
            return (opStatus, fetchResult)
        }
        
        let fetchOutcome = fetchExecutor(searchParams)
        
        let resultProcessor: (OSStatus, AnyObject?) -> String? = { status, rawData in
            guard status == errSecSuccess else { return nil }
            guard let binaryData = rawData as? Data else { return nil }
            return String(data: binaryData, encoding: .utf8)
        }
        
        return resultProcessor(fetchOutcome.status, fetchOutcome.data)
    }
    
    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        let removalQueryFactory: (String) -> [String: Any] = { accountKey in
            var deleteQuery: [String: Any] = [:]
            deleteQuery[kSecClass as String] = kSecClassGenericPassword
            deleteQuery[kSecAttrAccount as String] = accountKey
            let serviceIdentifier = Bundle.main.bundleIdentifier ?? "default.service"
            deleteQuery[kSecAttrService as String] = serviceIdentifier
            return deleteQuery
        }
        
        let deleteParams = removalQueryFactory(key)
        
        let removalExecutor: ([String: Any]) -> Void = { query in
            SecItemDelete(query as CFDictionary)
        }
        
        removalExecutor(deleteParams)
    }
}
