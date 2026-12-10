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
    private let ko_sessionKeys: [String] = ["token", "user_info"]
    
    // MARK: - Initialization
    public init(keychain: KoKeychain) {
        self.ko_keychain = keychain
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
        let resolve: (String?) -> String = { [weak self] existing in
            guard let self = self else { return UUID().uuidString }
            if let value = existing { return value }
            let generated = UUID().uuidString
            self.ko_keychain.ko_save(value: generated, key: self.ko_deviceIdKey)
            return generated
        }
        return resolve(ko_keychain.ko_read(key: ko_deviceIdKey))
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
        let persistMap: [(String, Any?)] = [
            ("token", user.ko_token),
            ("user_info", user.ko_userInfo)
        ]
        persistMap.forEach { key, value in
            UserDefaults.standard.set(value, forKey: key)
        }
        ko_applyUserToApp(user: user)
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
        return ko_buildUserFromDefaults(UserDefaults.standard)
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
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
        ko_sessionKeys.reduce(UserDefaults.standard) { defaults, key in
            defaults.removeObject(forKey: key)
            return defaults
        }
        ko_resetAppSession()
    }
    
    /// 从 UserDefaults 构建用户对象
    private func ko_buildUserFromDefaults(_ defaults: UserDefaults) -> KoUser? {
        let token = defaults.string(forKey: "token") ?? ""
        guard !token.isEmpty else { return nil }
        let userInfo = defaults.dictionary(forKey: "user_info")
        let userId = userInfo?["userId"] as? String ?? ""
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: false)
    }
    
    /// 将用户信息同步到内存单例
    private func ko_applyUserToApp(user: KoUser) {
        let app = KoApp.default
        app.ko_token = user.ko_token
        app.ko_user = user.ko_userInfo
        app.ko_userId = user.ko_userId
        app.ko_isNewUser = user.ko_isNewUser
    }
    
    /// 重置内存单例中的会话状态
    private func ko_resetAppSession() {
        let app = KoApp.default
        [app].forEach { instance in
            instance.ko_token = ""
            instance.ko_user = nil
            instance.ko_userId = ""
            instance.ko_isNewUser = false
        }
    }
}

extension KoUserRepository: KoUserSessionPort {
    public func ko_clearUserSession() {
        ko_clearUser()
    }
}
