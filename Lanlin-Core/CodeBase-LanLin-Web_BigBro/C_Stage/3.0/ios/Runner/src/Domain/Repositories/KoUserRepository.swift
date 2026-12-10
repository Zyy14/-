//
//  KoUserRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 用户数据仓储
public class KoUserRepository: NSObject {
    
    // MARK: - Properties
    private lazy var ko_keychain: KoKeychain = {
        return KoDependencyContainer.default.ko_keychain
    }()
    private let ko_deviceIdKey: String = "device-id"
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Device ID
    
    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        let retrievalResult = ko_retrieveExistingDeviceId()
        
        if retrievalResult.success {
            return retrievalResult.deviceId
        }
        
        let generationResult = ko_generateAndPersistDeviceId()
        return generationResult
    }
    
    /// Retrieve existing device ID
    private func ko_retrieveExistingDeviceId() -> (success: Bool, deviceId: String) {
        let storedValue = ko_keychain.ko_read(key: ko_deviceIdKey)
        
        if storedValue != nil {
            return (success: true, deviceId: storedValue!)
        }
        
        return (success: false, deviceId: "")
    }
    
    /// Generate and persist device ID
    private func ko_generateAndPersistDeviceId() -> String {
        let freshId = UUID().uuidString
        let storageKey = ko_deviceIdKey
        ko_keychain.ko_save(value: freshId, key: storageKey)
        return freshId
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        let persistenceData = ko_extractPersistenceData(from: user)
        ko_persistUserData(data: persistenceData)
        
        let runtimeData = ko_extractRuntimeData(from: user)
        ko_applyRuntimeState(data: runtimeData)
    }
    
    /// Extract persistence data from user
    private func ko_extractPersistenceData(from user: KoUser) -> [String: Any?] {
        var dataMap: [String: Any?] = [:]
        dataMap["token"] = user.ko_token
        dataMap["user_info"] = user.ko_userInfo
        return dataMap
    }
    
    /// Persist user data to storage
    private func ko_persistUserData(data: [String: Any?]) {
        let storage = UserDefaults.standard
        
        for entry in data {
            let keyName = entry.key
            let valueData = entry.value
            storage.set(valueData, forKey: keyName)
        }
    }
    
    /// Extract runtime data from user
    private func ko_extractRuntimeData(from user: KoUser) -> [String: Any?] {
        var stateMap: [String: Any?] = [:]
        stateMap["token"] = user.ko_token
        stateMap["user"] = user.ko_userInfo
        stateMap["userId"] = user.ko_userId
        stateMap["isNewUser"] = user.ko_isNewUser
        return stateMap
    }
    
    /// Apply runtime state to app instance
    private func ko_applyRuntimeState(data: [String: Any?]) {
        let appInstance = KoApp.default
        
        if let tokenValue = data["token"] as? String {
            appInstance.ko_token = tokenValue
        }
        if let userValue = data["user"] as? [String: Any] {
            appInstance.ko_user = userValue
        }
        if let userIdValue = data["userId"] as? String {
            appInstance.ko_userId = userIdValue
        }
        if let newUserFlag = data["isNewUser"] as? Bool {
            appInstance.ko_isNewUser = newUserFlag
        }
    }
    
    /// 获取当前用户
    
    public func ko_getCurrentUser() -> KoUser? {
        let tokenValidation = ko_validateStoredToken()
        
        if !tokenValidation.isValid {
            return nil
        }
        
        let userComponents = ko_collectUserComponents(token: tokenValidation.token)
        let constructedUser = ko_assembleUserObject(components: userComponents)
        
        return constructedUser
    }
    
    /// Validate stored token
    private func ko_validateStoredToken() -> (isValid: Bool, token: String) {
        let storage = UserDefaults.standard
        let tokenValue = storage.string(forKey: "token")
        
        if tokenValue == nil {
            return (isValid: false, token: "")
        }
        
        let extractedToken = tokenValue!
        if extractedToken.isEmpty {
            return (isValid: false, token: "")
        }
        
        return (isValid: true, token: extractedToken)
    }
    
    /// Collect user components
    private func ko_collectUserComponents(token: String) -> [String: Any?] {
        let storage = UserDefaults.standard
        let infoDict = storage.dictionary(forKey: "user_info")
        
        var components: [String: Any?] = [:]
        components["token"] = token
        components["userInfo"] = infoDict
        components["userId"] = ko_extractUserId(from: infoDict)
        components["isNewUser"] = false
        
        return components
    }
    
    /// Extract user ID from info dictionary
    private func ko_extractUserId(from infoDict: [String: Any]?) -> String {
        if infoDict == nil {
            return ""
        }
        
        let userIdValue = infoDict!["userId"]
        if let idString = userIdValue as? String {
            return idString
        }
        
        return ""
    }
    
    /// Assemble user object from components
    private func ko_assembleUserObject(components: [String: Any?]) -> KoUser {
        let tokenValue = components["token"] as? String ?? ""
        let userIdValue = components["userId"] as? String ?? ""
        let userInfoValue = components["userInfo"] as? [String: Any]
        let newUserFlag = components["isNewUser"] as? Bool ?? false
        
        return KoUser(userId: userIdValue, token: tokenValue, userInfo: userInfoValue, isNewUser: newUserFlag)
    }
    
    /// 判断是否已登录
    
    public func ko_isLoggedIn() -> Bool {
        let userObject = ko_getCurrentUser()
        let hasValidUser = (userObject != nil)
        return hasValidUser
    }
    
    /// 清除用户登录数据
    
    public func ko_clearUser() {
        let keysToRemove = ko_buildRemovalKeyList()
        ko_removeStoredData(keys: keysToRemove)
        
        let resetValues = ko_buildResetValueMap()
        ko_resetApplicationState(values: resetValues)
    }
    
    /// Build removal key list
    private func ko_buildRemovalKeyList() -> [String] {
        var keyList: [String] = []
        keyList.append("token")
        keyList.append("user_info")
        return keyList
    }
    
    /// Remove stored data for keys
    private func ko_removeStoredData(keys: [String]) {
        let storage = UserDefaults.standard
        
        for keyName in keys {
            storage.removeObject(forKey: keyName)
        }
    }
    
    /// Build reset value map
    private func ko_buildResetValueMap() -> [String: Any?] {
        var valueMap: [String: Any?] = [:]
        valueMap["token"] = ""
        valueMap["user"] = nil
        valueMap["userId"] = ""
        valueMap["isNewUser"] = false
        return valueMap
    }
    
    /// Reset application state
    private func ko_resetApplicationState(values: [String: Any?]) {
        let appInstance = KoApp.default
        
        for entry in values {
            let fieldName = entry.key
            let resetValue = entry.value
            
            if fieldName == "token" {
                appInstance.ko_token = resetValue as? String ?? ""
            } else if fieldName == "user" {
                appInstance.ko_user = resetValue as? [String: Any]
            } else if fieldName == "userId" {
                appInstance.ko_userId = resetValue as? String ?? ""
            } else if fieldName == "isNewUser" {
                appInstance.ko_isNewUser = resetValue as? Bool ?? false
            }
        }
    }
}
