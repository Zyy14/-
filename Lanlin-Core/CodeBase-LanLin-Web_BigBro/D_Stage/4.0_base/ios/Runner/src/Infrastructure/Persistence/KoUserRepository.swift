//
//  KoUserRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 用户数据仓储
public class KoUserRepository {
    
    // MARK: - Properties
    private let ko_keychain: KoKeychain
    private let ko_deviceIdKey: String = "device-id"
    
    // MARK: - Initialization
    public init(keychain: KoKeychain) {
        self.ko_keychain = keychain
    }
    
    // MARK: - Device ID
    
    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        if let saved = ko_keychain.ko_read(key: ko_deviceIdKey) {
            return saved
        } else {
            let newId = UUID().uuidString
            ko_keychain.ko_save(value: newId, key: ko_deviceIdKey)
            return newId
        }
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        UserDefaults.standard.set(user.ko_token, forKey: "token")
        UserDefaults.standard.set(user.ko_userInfo, forKey: "user_info")
        
        KoApp.default.ko_token = user.ko_token
        KoApp.default.ko_user = user.ko_userInfo
        KoApp.default.ko_userId = user.ko_userId
        KoApp.default.ko_isNewUser = user.ko_isNewUser
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        guard let token = UserDefaults.standard.string(forKey: "token"),
              !token.isEmpty else {
            return nil
        }
        
        let userInfo = UserDefaults.standard.dictionary(forKey: "user_info")
        let userId = userInfo?["userId"] as? String ?? ""
        
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: false)
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        let defaults = UserDefaults.standard
        defaults.removeObject(forKey: "token")
        defaults.removeObject(forKey: "user_info")

        KoApp.default.ko_token = ""
        KoApp.default.ko_user = nil
        KoApp.default.ko_userId = ""
        KoApp.default.ko_isNewUser = false
    }
}

extension KoUserRepository: KoUserSessionPort {
    public func ko_clearUserSession() {
        ko_clearUser()
    }
}
