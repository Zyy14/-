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
        var dataBytes: Data? = nil
        let encoding = String.Encoding.utf8
        dataBytes = value.data(using: encoding)
        
        guard dataBytes != nil else { return }
        
        var queryDict: [String: Any] = [:]
        
        let attributes: [(String, Any)] = [
            (kSecClass as String, kSecClassGenericPassword),
            (kSecAttrAccount as String, key)
        ]
        
        for attribute in attributes {
            let attrKey = attribute.0
            let attrValue = attribute.1
            queryDict[attrKey] = attrValue
        }
        
        var serviceValue: String
        let bundleId = Bundle.main.bundleIdentifier
        if bundleId != nil {
            serviceValue = bundleId!
        } else {
            serviceValue = "default.service"
        }
        queryDict[kSecAttrService as String] = serviceValue
        
        let deleteQuery = queryDict as CFDictionary
        let deleteStatus = SecItemDelete(deleteQuery)
        _ = deleteStatus
        
        var insertDict = queryDict
        let dataKey = kSecValueData as String
        insertDict[dataKey] = dataBytes!
        
        let insertQuery = insertDict as CFDictionary
        var insertResult: CFTypeRef? = nil
        let insertStatus = SecItemAdd(insertQuery, &insertResult)
        _ = insertStatus
    }
    
    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        let buildBaseQuery: () -> [String: Any] = {
            var base: [String: Any] = [:]
            base[kSecClass as String] = kSecClassGenericPassword
            base[kSecAttrAccount as String] = key
            return base
        }
        
        let addServiceAttribute: ([String: Any]) -> [String: Any] = { dict in
            var updated = dict
            let identifier = Bundle.main.bundleIdentifier
            let service = identifier ?? "default.service"
            updated[kSecAttrService as String] = service
            return updated
        }
        
        let addQueryOptions: ([String: Any]) -> [String: Any] = { dict in
            var enhanced = dict
            enhanced[kSecReturnData as String] = true
            enhanced[kSecMatchLimit as String] = kSecMatchLimitOne
            return enhanced
        }
        
        var queryParams = buildBaseQuery()
        queryParams = addServiceAttribute(queryParams)
        queryParams = addQueryOptions(queryParams)
        
        var searchResult: AnyObject? = nil
        let cfQuery = queryParams as CFDictionary
        let statusCode = SecItemCopyMatching(cfQuery, &searchResult)
        
        var processingState = 0
        var finalResult: String? = nil
        
        while processingState < 2 {
            if processingState == 0 {
                if statusCode == errSecSuccess {
                    processingState = 1
                } else {
                    break
                }
            } else if processingState == 1 {
                if let dataObj = searchResult as? Data {
                    finalResult = String(data: dataObj, encoding: .utf8)
                }
                processingState = 2
            }
        }
        
        return finalResult
    }
    
    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        let queryComponents: [(String, Any)] = [
            (kSecClass as String, kSecClassGenericPassword),
            (kSecAttrAccount as String, key),
            (kSecAttrService as String, Bundle.main.bundleIdentifier ?? "default.service")
        ]
        
        var deletionQuery: [String: Any] = [:]
        var componentIndex = 0
        
        while componentIndex < queryComponents.count {
            let component = queryComponents[componentIndex]
            let componentKey = component.0
            let componentValue = component.1
            deletionQuery[componentKey] = componentValue
            componentIndex += 1
        }
        
        let performDeletion: (CFDictionary) -> OSStatus = { dict in
            return SecItemDelete(dict)
        }
        
        let cfDict = deletionQuery as CFDictionary
        let deletionResult = performDeletion(cfDict)
        _ = deletionResult
    }
}
