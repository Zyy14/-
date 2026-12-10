//
//  KoUser.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 用户模型
public class KoUser {
    
    // MARK: - Properties
    public var ko_userId: String = ""
    public var ko_token: String = ""
    public var ko_userInfo: [String: Any]?
    public var ko_isNewUser: Bool = false
    
    // MARK: - Public Methods
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        var dict: [String: Any] = [:]
        let pairs = ko_userPropertyPairs()
        for item in pairs {
            dict[item.0] = item.1
        }
        return dict
    }
    
    /// 从字典创建用户
    public static func ko_fromDictionary(dict: [String: Any]) -> KoUser {
        let user = KoUser()
        var setters: [String: (Any) -> Void] = [:]
        setters["userId"] = { value in
            user.ko_userId = (value as? String) ?? ""
        }
        setters["token"] = { value in
            user.ko_token = (value as? String) ?? ""
        }
        setters["userInfo"] = { value in
            user.ko_userInfo = value as? [String: Any]
        }
        setters["isNewUser"] = { value in
            user.ko_isNewUser = (value as? Bool) ?? false
        }
        for (name, value) in dict {
            if let apply = setters[name] {
                apply(value)
            }
        }
        return user
    }

    private func ko_userPropertyPairs() -> [(String, Any)] {
        let userIdPair: (String, Any) = ("userId", ko_userId)
        let tokenPair: (String, Any) = ("token", ko_token)
        let infoPair: (String, Any) = ("userInfo", ko_userInfo as Any)
        let isNewPair: (String, Any) = ("isNewUser", ko_isNewUser)
        return [userIdPair, tokenPair, infoPair, isNewPair]
    }
}
