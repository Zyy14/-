//
//  KoUserRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 会话写入上下文，封装持久化与运行时的双写操作
private struct KoSessionContext {
    let token: String
    let userInfo: [String: Any]?
    let userId: String
    let isNewUser: Bool

    /// 从 KoUser 构建写入上下文
    static func ko_make(from user: KoUser) -> KoSessionContext {
        return KoSessionContext(
            token: user.ko_token,
            userInfo: user.ko_userInfo,
            userId: user.ko_userId,
            isNewUser: user.ko_isNewUser
        )
    }

    /// 空会话上下文，用于清除场景
    static func ko_empty() -> KoSessionContext {
        return KoSessionContext(token: "", userInfo: nil, userId: "", isNewUser: false)
    }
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
        let candidates: [() -> String?] = [
            { self.ko_keychain.ko_read(key: self.ko_deviceIdKey) },
        ]
        for provider in candidates {
            if let existing = provider() {
                return existing
            }
        }
        return ko_generateAndPersistDeviceId()
    }

    /// 生成新设备ID并持久化
    private func ko_generateAndPersistDeviceId() -> String {
        let newId = UUID().uuidString
        ko_keychain.ko_save(value: newId, key: ko_deviceIdKey)
        return newId
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        let ctx = KoSessionContext.ko_make(from: user)
        ko_persistSession(ctx)
        ko_applySessionToRuntime(ctx)
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        return ko_buildUserFromDefaults()
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        ["token", "user_info"].forEach { UserDefaults.standard.removeObject(forKey: $0) }
        ko_applySessionToRuntime(KoSessionContext.ko_empty())
    }

    // MARK: - Private Helpers

    /// 将会话上下文写入 UserDefaults
    private func ko_persistSession(_ ctx: KoSessionContext) {
        let defaults = UserDefaults.standard
        let persistMap: [(String, Any?)] = [
            ("token", ctx.token),
            ("user_info", ctx.userInfo),
        ]
        persistMap.forEach { key, value in
            defaults.set(value, forKey: key)
        }
    }

    /// 将会话上下文同步到运行时单例
    private func ko_applySessionToRuntime(_ ctx: KoSessionContext) {
        let app = KoApp.default
        app.ko_token = ctx.token
        app.ko_user = ctx.userInfo
        app.ko_userId = ctx.userId
        app.ko_isNewUser = ctx.isNewUser
    }

    /// 从 UserDefaults 读取并构建 KoUser
    private func ko_buildUserFromDefaults() -> KoUser? {
        let defaults = UserDefaults.standard
        let tokenOpt = defaults.string(forKey: "token")
        guard let token = tokenOpt, !token.isEmpty else { return nil }
        let userInfo = defaults.dictionary(forKey: "user_info")
        let userId = userInfo?["userId"] as? String ?? ""
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: false)
    }
}

extension KoUserRepository: KoUserSessionPort {
    public func ko_clearUserSession() {
        ko_clearUser()
    }
}
