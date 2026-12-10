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

    /// 读取已存储的设备ID
    private func ko_resolveStoredDeviceId() -> String? {
        return ko_keychain.ko_read(key: ko_deviceIdKey)
    }

    /// 生成并持久化新设备ID
    private func ko_generateAndPersistDeviceId() -> String {
        let candidate = UUID().uuidString
        ko_keychain.ko_save(value: candidate, key: ko_deviceIdKey)
        return candidate
    }

    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        return ko_resolveStoredDeviceId() ?? ko_generateAndPersistDeviceId()
    }
    
    // MARK: - User Session

    /// 将用户数据写入持久化存储
    private func ko_persistUserFields(user: KoUser) {
        let storage = UserDefaults.standard
        let fields: [(String, Any?)] = [
            ("token", user.ko_token),
            ("user_info", user.ko_userInfo)
        ]
        fields.forEach { key, value in
            storage.set(value, forKey: key)
        }
    }

    /// 将用户数据同步至运行时单例
    private func ko_applyUserToRuntime(user: KoUser) {
        let app = KoApp.default
        let actions: [() -> Void] = [
            { app.ko_token = user.ko_token },
            { app.ko_user = user.ko_userInfo },
            { app.ko_userId = user.ko_userId },
            { app.ko_isNewUser = user.ko_isNewUser }
        ]
        actions.forEach { $0() }
    }
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        ko_persistUserFields(user: user)
        ko_applyUserToRuntime(user: user)
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        return UserDefaults.standard.string(forKey: "token")
            .flatMap { $0.isEmpty ? nil : $0 }
            .map { token -> KoUser in
                let userInfo = UserDefaults.standard.dictionary(forKey: "user_info")
                let userId = userInfo?["userId"] as? String ?? ""
                return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: false)
            }
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        ko_wipeStoredSession()
        ko_resetRuntimeSession()
    }

    /// 清除持久化层会话数据
    private func ko_wipeStoredSession() {
        ["token", "user_info"].forEach { UserDefaults.standard.removeObject(forKey: $0) }
    }

    /// 重置运行时层会话状态
    private func ko_resetRuntimeSession() {
        let app = KoApp.default
        let resets: [() -> Void] = [
            { app.ko_token = "" },
            { app.ko_user = nil },
            { app.ko_userId = "" },
            { app.ko_isNewUser = false }
        ]
        resets.forEach { $0() }
    }
}

extension KoUserRepository: KoUserSessionPort {
    public func ko_clearUserSession() {
        ko_clearUser()
    }
}
