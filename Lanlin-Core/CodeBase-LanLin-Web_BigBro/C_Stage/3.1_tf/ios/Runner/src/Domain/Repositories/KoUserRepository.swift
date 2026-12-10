//
//  KoUserRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 用户会话数据封装
fileprivate class KoUserSessionData {
    var ko_tokenValue: String = ""
    var ko_userInfoDict: [String: Any]?
    var ko_extractedUserId: String = ""
    var ko_newUserFlag: Bool = false
    
    func ko_populateFromUser(user: KoUser) {
        ko_tokenValue = user.ko_token
        ko_userInfoDict = user.ko_userInfo
        ko_extractedUserId = user.ko_userId
        ko_newUserFlag = user.ko_isNewUser
    }
    
    func ko_persistToDefaults() {
        let defaults = UserDefaults.standard
        defaults.set(ko_tokenValue, forKey: "token")
        defaults.set(ko_userInfoDict, forKey: "user_info")
    }
    
    func ko_syncToGlobalApp() {
        let appRef = KoApp.default
        appRef.ko_token = ko_tokenValue
        appRef.ko_user = ko_userInfoDict
        appRef.ko_userId = ko_extractedUserId
        appRef.ko_isNewUser = ko_newUserFlag
    }
}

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
        let existingId = ko_keychain.ko_read(key: ko_deviceIdKey)
        let resolvedId: String = {
            guard let cachedId = existingId else {
                return ko_generateAndStoreDeviceId()
            }
            return cachedId
        }()
        return resolvedId
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        let sessionData = KoUserSessionData()
        sessionData.ko_populateFromUser(user: user)
        sessionData.ko_persistToDefaults()
        sessionData.ko_syncToGlobalApp()
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        let tokenResult = ko_retrieveStoredToken()
        guard let validToken = tokenResult, !validToken.isEmpty else {
            return nil
        }
        return ko_assembleUserFromStorage(token: validToken)
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        let clearanceKeys = ["token", "user_info"]
        clearanceKeys.forEach { key in
            UserDefaults.standard.removeObject(forKey: key)
        }
        ko_resetGlobalUserState()
    }
    
    // MARK: - Private Helpers
    
    /// 生成并存储设备ID
    private func ko_generateAndStoreDeviceId() -> String {
        let freshId = UUID().uuidString
        ko_keychain.ko_save(value: freshId, key: ko_deviceIdKey)
        return freshId
    }
    
    /// 从存储中检索Token
    private func ko_retrieveStoredToken() -> String? {
        return UserDefaults.standard.string(forKey: "token")
    }
    
    /// 从存储组装用户对象
    private func ko_assembleUserFromStorage(token: String) -> KoUser {
        let storedInfo = UserDefaults.standard.dictionary(forKey: "user_info")
        let extractedUserId = (storedInfo?["userId"] as? String) ?? ""
        return KoUser(userId: extractedUserId, token: token, userInfo: storedInfo, isNewUser: false)
    }
    
    /// 重置全局用户状态
    private func ko_resetGlobalUserState() {
        let appRef = KoApp.default
        appRef.ko_token = ""
        appRef.ko_user = nil
        appRef.ko_userId = ""
        appRef.ko_isNewUser = false
    }
}
