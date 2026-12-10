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
    
    // MARK: - Public Methods
    
    /// 保存数据到钥匙串
    public func ko_save(value: String, key: String) {
        /* 原实现保留：
        let data = value.data(using: .utf8)!
        
        let query: [String: Any] = [
            kSecClass as String       : kSecClassGenericPassword,
            kSecAttrAccount as String : key,
            kSecAttrService as String : Bundle.main.bundleIdentifier ?? "default.service"
        ]
        SecItemDelete(query as CFDictionary)
        
        var newQuery = query
        newQuery[kSecValueData as String] = data
        SecItemAdd(newQuery as CFDictionary, nil)
        */
        
        let encodedPayload = value.data(using: .utf8)!
        
        let operationContext = ko_buildStorageContext(account: key)
        ko_executeStorageOperation(context: operationContext, payload: encodedPayload)
    }
    
    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        /* 原实现保留：
        let query: [String: Any] = [
            kSecClass as String       : kSecClassGenericPassword,
            kSecAttrAccount as String : key,
            kSecAttrService as String : Bundle.main.bundleIdentifier ?? "default.service",
            kSecReturnData as String  : true,
            kSecMatchLimit as String  : kSecMatchLimitOne
        ]
        
        var result: AnyObject?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        
        if status == errSecSuccess, let data = result as? Data {
            return String(data: data, encoding: .utf8)
        }
        return nil
        */
        
        let retrievalSpec = ko_constructRetrievalSpecification(for: key)
        return ko_performRetrievalAndDecode(specification: retrievalSpec)
    }
    
    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        /* 原实现保留：
        let query: [String: Any] = [
            kSecClass as String       : kSecClassGenericPassword,
            kSecAttrAccount as String : key,
            kSecAttrService as String : Bundle.main.bundleIdentifier ?? "default.service"
        ]
        
        SecItemDelete(query as CFDictionary)
        */
        
        let removalDescriptor = ko_generateRemovalDescriptor(identifier: key)
        ko_applyRemovalOperation(descriptor: removalDescriptor)
    }
    
    // MARK: - Private Helper Methods
    
    private func ko_buildStorageContext(account: String) -> [String: Any] {
        var contextAttributes = [String: Any]()
        contextAttributes[kSecClass as String] = kSecClassGenericPassword
        contextAttributes[kSecAttrAccount as String] = account
        
        let serviceIdentifier = Bundle.main.bundleIdentifier ?? "default.service"
        contextAttributes[kSecAttrService as String] = serviceIdentifier
        
        return contextAttributes
    }
    
    private func ko_executeStorageOperation(context: [String: Any], payload: Data) {
        let removalSpec = context as CFDictionary
        SecItemDelete(removalSpec)
        
        var insertionAttributes = context
        insertionAttributes[kSecValueData as String] = payload
        
        let insertionSpec = insertionAttributes as CFDictionary
        SecItemAdd(insertionSpec, nil)
    }
    
    private func ko_constructRetrievalSpecification(for identifier: String) -> [String: Any] {
        let baseAttributes = ko_buildBaseQueryAttributes(account: identifier)
        var retrievalAttributes = baseAttributes
        
        retrievalAttributes[kSecReturnData as String] = true
        retrievalAttributes[kSecMatchLimit as String] = kSecMatchLimitOne
        
        return retrievalAttributes
    }
    
    private func ko_buildBaseQueryAttributes(account: String) -> [String: Any] {
        let bundleService = Bundle.main.bundleIdentifier ?? "default.service"
        
        return [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrAccount as String: account,
            kSecAttrService as String: bundleService
        ]
    }
    
    private func ko_performRetrievalAndDecode(specification: [String: Any]) -> String? {
        var rawResult: AnyObject?
        let queryStatus = SecItemCopyMatching(specification as CFDictionary, &rawResult)
        
        guard queryStatus == errSecSuccess else { return nil }
        guard let dataResult = rawResult as? Data else { return nil }
        
        return String(data: dataResult, encoding: .utf8)
    }
    
    private func ko_generateRemovalDescriptor(identifier: String) -> CFDictionary {
        let attributes = ko_buildBaseQueryAttributes(account: identifier)
        return attributes as CFDictionary
    }
    
    private func ko_applyRemovalOperation(descriptor: CFDictionary) {
        SecItemDelete(descriptor)
    }
}
