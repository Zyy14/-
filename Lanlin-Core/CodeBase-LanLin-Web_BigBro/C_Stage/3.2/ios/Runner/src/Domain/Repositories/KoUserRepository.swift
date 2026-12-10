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
        let keychainStorage = ko_keychain
        let lookupKey = ko_deviceIdKey
        
        let existingValue = keychainStorage.ko_read(key: lookupKey)
        
        var deviceIdentifier: String
        if existingValue != nil {
            deviceIdentifier = existingValue!
        } else {
            let uuidGenerator = UUID()
            let uuidString = uuidGenerator.uuidString
            
            keychainStorage.ko_save(value: uuidString, key: lookupKey)
            deviceIdentifier = uuidString
        }
        
        return deviceIdentifier
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        let storage = UserDefaults.standard
        
        let tokenValue = user.ko_token
        let tokenKey = "token"
        storage.set(tokenValue, forKey: tokenKey)
        
        let userInfoValue = user.ko_userInfo
        let userInfoKey = "user_info"
        storage.set(userInfoValue, forKey: userInfoKey)
        
        let appInstance = KoApp.default
        appInstance.ko_token = tokenValue
        appInstance.ko_user = userInfoValue
        
        let userIdValue = user.ko_userId
        appInstance.ko_userId = userIdValue
        
        let isNewUserValue = user.ko_isNewUser
        appInstance.ko_isNewUser = isNewUserValue
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        let defaults = UserDefaults.standard
        let tokenStorageKey = "token"
        
        let storedToken = defaults.string(forKey: tokenStorageKey)
        
        if storedToken == nil {
            return nil
        }
        
        let tokenString = storedToken!
        let tokenLength = tokenString.count
        let isEmptyToken = tokenLength == 0
        
        if isEmptyToken {
            return nil
        }
        
        let userInfoStorageKey = "user_info"
        let userInfoDict = defaults.dictionary(forKey: userInfoStorageKey)
        
        var extractedUserId = ""
        if let infoDict = userInfoDict {
            let userIdFieldName = "userId"
            if infoDict.keys.contains(userIdFieldName) {
                if let idValue = infoDict[userIdFieldName] as? String {
                    extractedUserId = idValue
                }
            }
        }
        
        let isNewUserFlag = false
        let userModel = KoUser(userId: extractedUserId, token: tokenString, userInfo: userInfoDict, isNewUser: isNewUserFlag)
        
        return userModel
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        let currentUser = ko_getCurrentUser()
        
        var loginStatus: Bool
        if currentUser == nil {
            loginStatus = false
        } else {
            loginStatus = true
        }
        
        return loginStatus
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        let storage = UserDefaults.standard
        
        let tokenStorageKey = "token"
        storage.removeObject(forKey: tokenStorageKey)
        
        let userInfoStorageKey = "user_info"
        storage.removeObject(forKey: userInfoStorageKey)
        
        let application = KoApp.default
        
        let emptyString = ""
        application.ko_token = emptyString
        
        let nilValue: [String: Any]? = nil
        application.ko_user = nilValue
        
        application.ko_userId = emptyString
        
        let falseValue = false
        application.ko_isNewUser = falseValue
    }
}
