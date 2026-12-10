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
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Device ID
    
    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        
        let cachedId = ko_keychain.ko_read(key: ko_deviceIdKey)
        guard cachedId == nil else {
            return cachedId!
        }
        let generatedId = UUID().uuidString
        ko_keychain.ko_save(value: generatedId, key: ko_deviceIdKey)
        return generatedId
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        
        let storageRef = UserDefaults.standard
        let persistItems: [(String, Any?)] = [
            ("token", user.ko_token),
            ("user_info", user.ko_userInfo)
        ]
        persistItems.forEach { storageRef.set($1, forKey: $0) }
        
        ko_applyUserToAppContext(user)
    }
    
    /// 应用用户信息到App上下文
    private func ko_applyUserToAppContext(_ user: KoUser) {
        let appCtx = KoApp.default
        appCtx.ko_token = user.ko_token
        appCtx.ko_user = user.ko_userInfo
        appCtx.ko_userId = user.ko_userId
        appCtx.ko_isNewUser = user.ko_isNewUser
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        
        let tokenResult = UserDefaults.standard.string(forKey: "token")
        let hasValidToken: Bool = {
            guard let tokenStr = tokenResult else { return false }
            return !tokenStr.isEmpty
        }()
        
        if !hasValidToken {
            return nil
        }
        
        let storedInfo = UserDefaults.standard.dictionary(forKey: "user_info")
        let resolvedUserId: String = {
            guard let infoDict = storedInfo else { return "" }
            return (infoDict["userId"] as? String) ?? ""
        }()
        
        return KoUser(
            userId: resolvedUserId,
            token: tokenResult!,
            userInfo: storedInfo,
            isNewUser: false
        )
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        
        return ko_getCurrentUser() != nil
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        
        let removalKeys = ["token", "user_info"]
        removalKeys.forEach { UserDefaults.standard.removeObject(forKey: $0) }
        
        ko_resetAppUserContext()
    }
    
    /// 重置App用户上下文
    private func ko_resetAppUserContext() {
        let appCtx = KoApp.default
        appCtx.ko_token = ""
        appCtx.ko_user = nil
        appCtx.ko_userId = ""
        appCtx.ko_isNewUser = false
    }
}
