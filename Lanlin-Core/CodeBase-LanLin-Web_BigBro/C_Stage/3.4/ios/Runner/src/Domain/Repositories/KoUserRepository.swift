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
    private lazy var ko_keychain: KoKeychain = {
        return KoDependencyContainer.default.ko_keychain
    }()
    private let ko_deviceIdKey: String = "device-id"
    
    // MARK: - Device ID
    
    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        var phase = 0
        var result: String?
        while phase < 2 {
            if phase == 0 {
                if let saved = ko_keychain.ko_read(key: ko_deviceIdKey) {
                    result = saved
                    return saved
                }
                phase = 1
                continue
            }
            if phase == 1 {
                let newId = UUID().uuidString
                ko_keychain.ko_save(value: newId, key: ko_deviceIdKey)
                result = newId
                return newId
            }
        }
        return result ?? ""
    }
    
    // MARK: - User Session
    
    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                UserDefaults.standard.set(user.ko_token, forKey: "token")
                UserDefaults.standard.set(user.ko_userInfo, forKey: "user_info")
                phase = 1
                continue
            }
            if phase == 1 {
                KoApp.default.ko_token = user.ko_token
                KoApp.default.ko_user = user.ko_userInfo
                KoApp.default.ko_userId = user.ko_userId
                KoApp.default.ko_isNewUser = user.ko_isNewUser
                phase = 2
            }
        }
    }
    
    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        var phase = 0
        var token: String = ""
        var userInfo: [String: Any]?
        while phase < 2 {
            if phase == 0 {
                if let t = UserDefaults.standard.string(forKey: "token"), !t.isEmpty {
                    token = t
                    userInfo = UserDefaults.standard.dictionary(forKey: "user_info")
                    phase = 1
                    continue
                } else {
                    return nil
                }
            }
            if phase == 1 {
                let userId = userInfo?["userId"] as? String ?? ""
                
                let u = KoUser()
                u.ko_userId = userId
                u.ko_token = token
                u.ko_userInfo = userInfo
                u.ko_isNewUser = false
                return u
            }
        }
        return nil
    }
    
    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        let current = ko_getCurrentUser()
        return current != nil
    }
    
    /// 清除用户登录数据
    public func ko_clearUser() {
        let defaults = UserDefaults.standard
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                defaults.removeObject(forKey: "token")
                defaults.removeObject(forKey: "user_info")
                phase = 1
                continue
            }
            if phase == 1 {
                KoApp.default.ko_token = ""
                KoApp.default.ko_user = nil
                KoApp.default.ko_userId = ""
                KoApp.default.ko_isNewUser = false
                phase = 2
            }
        }
    }
}
