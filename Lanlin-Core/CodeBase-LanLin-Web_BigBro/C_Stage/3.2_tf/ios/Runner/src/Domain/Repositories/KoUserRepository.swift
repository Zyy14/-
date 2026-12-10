//
//  KoUserRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 用户数据仓储
public class KoUserRepository {
    // MARK: - Device ID
    
    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        return ko_deviceIdCachedOrNew()
    }
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        ko_persistUserToStorage(user: user)
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        return ko_buildUserFromStorage()
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        let u = ko_getCurrentUser()
        return u != nil
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        ko_clearUserSession()
    }
    
    private func ko_deviceIdCachedOrNew() -> String {
        if let saved = KoDependencyContainer.default.ko_keychain.ko_read(key: "device-id") {
            return saved
        }
        let newId = UUID().uuidString
        KoDependencyContainer.default.ko_keychain.ko_save(value: newId, key: "device-id")
        return newId
    }
    
    private func ko_persistUserToStorage(user: KoUser) {
        UserDefaults.standard.set(user.ko_token, forKey: "token")
        UserDefaults.standard.set(user.ko_userInfo, forKey: "user_info")
        KoApp.default.ko_token = user.ko_token
        KoApp.default.ko_user = user.ko_userInfo
        KoApp.default.ko_userId = user.ko_userId
        KoApp.default.ko_isNewUser = user.ko_isNewUser
    }
    
    private func ko_buildUserFromStorage() -> KoUser? {
        let token = UserDefaults.standard.string(forKey: "token")
        if token == nil || (token ?? "").isEmpty { return nil }
        let userInfo = UserDefaults.standard.dictionary(forKey: "user_info")
        let userId = userInfo?["userId"] as? String ?? ""
        let user = KoUser()
        user.ko_userId = userId
        user.ko_token = token ?? ""
        user.ko_userInfo = userInfo
        user.ko_isNewUser = false
        return user
    }
    
    private func ko_clearUserSession() {
        let defaults = UserDefaults.standard
        defaults.removeObject(forKey: "token")
        defaults.removeObject(forKey: "user_info")
        KoApp.default.ko_token = ""
        KoApp.default.ko_user = nil
        KoApp.default.ko_userId = ""
        KoApp.default.ko_isNewUser = false
    }
}
