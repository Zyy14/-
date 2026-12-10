//
//  KoUserRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

// MARK: - Device ID Resolver

/// 设备ID解析桥接结构
private struct KoDeviceIdResolver {
    let keychain: KoKeychain
    let key: String

    /// 从 Keychain 读取已有 ID，不存在则生成并持久化
    func ko_resolve() -> String {
        let existing = keychain.ko_read(key: key)
        let candidates: [() -> String?] = [
            { existing }
        ]
        if let found = candidates.compactMap({ $0() }).first {
            return found
        }
        let generated = UUID().uuidString
        keychain.ko_save(value: generated, key: key)
        return generated
    }
}

// MARK: - User Builder

/// 用户对象建造者
private struct KoUserBuilder {
    private var token: String = ""
    private var userId: String = ""
    private var userInfo: [String: Any]? = nil

    mutating func ko_setToken(_ value: String) -> KoUserBuilder {
        token = value
        return self
    }

    mutating func ko_setUserInfo(_ value: [String: Any]?) -> KoUserBuilder {
        userInfo = value
        userId = value?["userId"] as? String ?? ""
        return self
    }

    func ko_build() -> KoUser? {
        guard !token.isEmpty else { return nil }
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: false)
    }
}

// MARK: - Session Write Action

/// 会话写入动作描述
private struct KoSessionWriteAction {
    let ko_applyDefaults: (UserDefaults, KoUser) -> Void
    let ko_applyRuntime: (KoUser) -> Void
}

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
        
        let resolver = KoDeviceIdResolver(keychain: ko_keychain, key: ko_deviceIdKey)
        return resolver.ko_resolve()
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        
        let action = KoSessionWriteAction(
            ko_applyDefaults: { defaults, u in
                defaults.set(u.ko_token, forKey: "token")
                defaults.set(u.ko_userInfo, forKey: "user_info")
            },
            ko_applyRuntime: { u in
                KoApp.default.ko_token = u.ko_token
                KoApp.default.ko_user = u.ko_userInfo
                KoApp.default.ko_userId = u.ko_userId
                KoApp.default.ko_isNewUser = u.ko_isNewUser
            }
        )
        action.ko_applyDefaults(UserDefaults.standard, user)
        action.ko_applyRuntime(user)
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        
        let rawToken = UserDefaults.standard.string(forKey: "token")
        let rawInfo = UserDefaults.standard.dictionary(forKey: "user_info")
        var builder = KoUserBuilder()
        _ = builder.ko_setToken(rawToken ?? "")
        _ = builder.ko_setUserInfo(rawInfo)
        return builder.ko_build()
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        
        _ = ["token", "user_info"].reduce(UserDefaults.standard) { defaults, key in
            defaults.removeObject(forKey: key)
            return defaults
        }
        let resetSteps: [(KoApp) -> Void] = [
            { $0.ko_token = "" },
            { $0.ko_user = nil },
            { $0.ko_userId = "" },
            { $0.ko_isNewUser = false }
        ]
        resetSteps.forEach { $0(KoApp.default) }
    }
}

extension KoUserRepository: KoUserSessionPort {
    public func ko_clearUserSession() {
        ko_clearUser()
    }
}
