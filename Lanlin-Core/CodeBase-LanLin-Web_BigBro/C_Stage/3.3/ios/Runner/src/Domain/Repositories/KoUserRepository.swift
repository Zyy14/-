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
    
    private lazy var ko_sessionBindings: [(KoUser, KoApp) -> Void] = {
        return [
            { u, app in app.ko_token = u.ko_token },
            { u, app in app.ko_user = u.ko_userInfo },
            { u, app in app.ko_userId = u.ko_userId },
            { u, app in app.ko_isNewUser = u.ko_isNewUser }
        ]
    }()
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Device ID
    
    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        let existing = ko_keychain.ko_read(key: ko_deviceIdKey)
        guard existing == nil else { return existing! }
        let generated = UUID().uuidString
        ko_keychain.ko_save(value: generated, key: ko_deviceIdKey)
        return generated
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        let store = UserDefaults.standard
        let pairs: [(Any?, String)] = [
            (user.ko_token, "token"),
            (user.ko_userInfo, "user_info")
        ]
        pairs.forEach { val, key in store.set(val, forKey: key) }
        
        ko_sessionBindings.forEach { bind in
            bind(user, KoApp.default)
        }
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        let snapshot = ko_readSessionSnapshot()
        guard let token = snapshot["token"] as? String else { return nil }
        guard !token.isEmpty else { return nil }
        let info = snapshot["user_info"] as? [String: Any]
        let uid = info?["userId"] as? String ?? ""
        return KoUser(userId: uid, token: token, userInfo: info, isNewUser: false)
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        let keysToWipe = ["token", "user_info"]
        keysToWipe.forEach { UserDefaults.standard.removeObject(forKey: $0) }
        
        let blankUser = KoUser()
        ko_sessionBindings.forEach { bind in
            bind(blankUser, KoApp.default)
        }
    }
    
    /// 从UserDefaults读取会话快照
    private func ko_readSessionSnapshot() -> [String: Any] {
        var bag: [String: Any] = [:]
        let defaults = UserDefaults.standard
        bag["token"] = defaults.string(forKey: "token")
        bag["user_info"] = defaults.dictionary(forKey: "user_info")
        return bag
    }
}
