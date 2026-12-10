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
    private let ko_tokenStorageKey: String = "token"
    private let ko_userInfoStorageKey: String = "user_info"
    private let ko_userIdFieldName: String = "userId"
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Device ID
    
    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        /* 原实现保留：
        if let saved = ko_keychain.ko_read(key: ko_deviceIdKey) {
            return saved
        } else {
            let newId = UUID().uuidString
            ko_keychain.ko_save(value: newId, key: ko_deviceIdKey)
            return newId
        }
        */
        
        let retrievalHandler: (String) -> String? = { [weak self] storageKey in
            guard let self = self else { return nil }
            return self.ko_keychain.ko_read(key: storageKey)
        }
        
        let generationHandler: (String) -> String = { [weak self] storageKey in
            guard let self = self else { return "" }
            let identifier = UUID().uuidString
            self.ko_keychain.ko_save(value: identifier, key: storageKey)
            return identifier
        }
        
        let deviceIdentifier = retrievalHandler(ko_deviceIdKey)
        let finalResult = deviceIdentifier ?? generationHandler(ko_deviceIdKey)
        return finalResult
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        /* 原实现保留：
        UserDefaults.standard.set(user.ko_token, forKey: "token")
        UserDefaults.standard.set(user.ko_userInfo, forKey: "user_info")
        
        KoApp.default.ko_token = user.ko_token
        KoApp.default.ko_user = user.ko_userInfo
        KoApp.default.ko_userId = user.ko_userId
        KoApp.default.ko_isNewUser = user.ko_isNewUser
        */
        
        let persistenceOperations: [(String, Any?)] = [
            (ko_tokenStorageKey, user.ko_token),
            (ko_userInfoStorageKey, user.ko_userInfo)
        ]
        
        ko_executePersistenceChain(operations: persistenceOperations)
        
        let runtimeStateUpdater: (KoUser) -> Void = { userData in
            let globalState = KoApp.default
            globalState.ko_token = userData.ko_token
            globalState.ko_user = userData.ko_userInfo
            globalState.ko_userId = userData.ko_userId
            globalState.ko_isNewUser = userData.ko_isNewUser
        }
        
        runtimeStateUpdater(user)
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        /* 原实现保留：
        guard let token = UserDefaults.standard.string(forKey: "token"),
              !token.isEmpty else {
            return nil
        }
        
        let userInfo = UserDefaults.standard.dictionary(forKey: "user_info")
        let userId = userInfo?["userId"] as? String ?? ""
        
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: false)
        */
        
        let tokenValidator: (String?) -> String? = { tokenValue in
            guard let token = tokenValue, !token.isEmpty else {
                return nil
            }
            return token
        }
        
        let storage = UserDefaults.standard
        let rawToken = storage.string(forKey: ko_tokenStorageKey)
        
        guard let validatedToken = tokenValidator(rawToken) else {
            return nil
        }
        
        let userDataExtractor: ([String: Any]?) -> (String, [String: Any]?) = { [weak self] info in
            guard let self = self else { return ("", nil) }
            let extractedId = info?[self.ko_userIdFieldName] as? String ?? ""
            return (extractedId, info)
        }
        
        let retrievedInfo = storage.dictionary(forKey: ko_userInfoStorageKey)
        let (extractedUserId, finalInfo) = userDataExtractor(retrievedInfo)
        
        let userBuilder: (String, String, [String: Any]?) -> KoUser = { id, token, info in
            return KoUser(userId: id, token: token, userInfo: info, isNewUser: false)
        }
        
        return userBuilder(extractedUserId, validatedToken, finalInfo)
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        /* 原实现保留：
        return ko_getCurrentUser() != nil
        */
        
        let sessionChecker: () -> Bool = { [weak self] in
            guard let self = self else { return false }
            let userSession = self.ko_getCurrentUser()
            
            switch userSession {
            case .some:
                return true
            case .none:
                return false
            }
        }
        
        return sessionChecker()
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        /* 原实现保留：
        let defaults = UserDefaults.standard
        defaults.removeObject(forKey: "token")
        defaults.removeObject(forKey: "user_info")
        
        KoApp.default.ko_token = ""
        KoApp.default.ko_user = nil
        KoApp.default.ko_userId = ""
        KoApp.default.ko_isNewUser = false
        */
        
        let storageKeys = [ko_tokenStorageKey, ko_userInfoStorageKey]
        ko_performStorageCleanup(keys: storageKeys)
        
        ko_applyRuntimeStateReset()
    }
    
    // MARK: - Private Helper Methods
    
    /// 执行持久化操作链
    private func ko_executePersistenceChain(operations: [(String, Any?)]) {
        let storage = UserDefaults.standard
        operations.forEach { keyValuePair in
            let (storageKey, valueToStore) = keyValuePair
            storage.set(valueToStore, forKey: storageKey)
        }
    }
    
    /// 执行存储清理操作
    private func ko_performStorageCleanup(keys: [String]) {
        let persistenceManager = UserDefaults.standard
        keys.forEach { removalKey in
            persistenceManager.removeObject(forKey: removalKey)
        }
    }
    
    /// 应用运行时状态重置
    private func ko_applyRuntimeStateReset() {
        let applicationState = KoApp.default
        let emptyTokenValue = ""
        let emptyUserIdValue = ""
        let defaultNewUserFlag = false
        
        applicationState.ko_token = emptyTokenValue
        applicationState.ko_user = nil
        applicationState.ko_userId = emptyUserIdValue
        applicationState.ko_isNewUser = defaultNewUserFlag
    }
}
