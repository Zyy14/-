//
//  KoUserRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 用户持久化写入策略协议
private protocol KoUserWriteStrategy {
    func ko_apply(user: KoUser)
}

/// UserDefaults 写入策略
private struct KoDefaultsWriteStrategy: KoUserWriteStrategy {
    func ko_apply(user: KoUser) {
        UserDefaults.standard.set(user.ko_token, forKey: "token")
        UserDefaults.standard.set(user.ko_userInfo, forKey: "user_info")
    }
}

/// 运行时全局状态写入策略
private struct KoRuntimeWriteStrategy: KoUserWriteStrategy {
    func ko_apply(user: KoUser) {
        KoApp.default.ko_token = user.ko_token
        KoApp.default.ko_user = user.ko_userInfo
        KoApp.default.ko_userId = user.ko_userId
        KoApp.default.ko_isNewUser = user.ko_isNewUser
    }
}

/// 用户数据仓储
public class KoUserRepository {
    
    // MARK: - Properties
    private let ko_keychain: KoKeychain
    private let ko_deviceIdKey: String = "device-id"
    private let ko_writeStrategies: [KoUserWriteStrategy] = [KoDefaultsWriteStrategy(), KoRuntimeWriteStrategy()]
    
    // MARK: - Initialization
    public init(keychain: KoKeychain) {
        self.ko_keychain = keychain
    }
    
    // MARK: - Device ID
    
    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        let candidates: [() -> String?] = [
            { [weak self] in self?.ko_keychain.ko_read(key: self?.ko_deviceIdKey ?? "") },
            { [weak self] in
                guard let repo = self else { return nil }
                let id = UUID().uuidString
                repo.ko_keychain.ko_save(value: id, key: repo.ko_deviceIdKey)
                return id
            }
        ]
        return candidates.lazy.compactMap { $0() }.first ?? UUID().uuidString
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        ko_writeStrategies.forEach { $0.ko_apply(user: user) }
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
        ko_applyDefaultsReset()
        ko_applyRuntimeReset()
    }
    
    /// 重置 UserDefaults 中的用户数据
    private func ko_applyDefaultsReset() {
        ["token", "user_info"].forEach { UserDefaults.standard.removeObject(forKey: $0) }
    }
    
    /// 重置运行时全局状态
    private func ko_applyRuntimeReset() {
        let app = KoApp.default
        let resetActions: [() -> Void] = [
            { app.ko_token = "" },
            { app.ko_user = nil },
            { app.ko_userId = "" },
            { app.ko_isNewUser = false }
        ]
        resetActions.forEach { $0() }
    }
}

extension KoUserRepository: KoUserSessionPort {
    public func ko_clearUserSession() {
        ko_clearUser()
    }
}
