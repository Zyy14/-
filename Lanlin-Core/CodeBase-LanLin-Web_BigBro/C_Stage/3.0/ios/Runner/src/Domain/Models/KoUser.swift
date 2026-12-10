//
//  KoUser.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 用户模型
public class KoUser: NSObject {
    
    // MARK: - Properties
    public var ko_userId: String = ""
    public var ko_token: String = ""
    public var ko_userInfo: [String: Any]?
    public var ko_isNewUser: Bool = false
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    public init(userId: String, token: String, userInfo: [String: Any]?, isNewUser: Bool) {
        self.ko_userId = userId
        self.ko_token = token
        self.ko_userInfo = userInfo
        self.ko_isNewUser = isNewUser
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        var dict: [String: Any] = [:]
        dict["userId"] = ko_userId
        dict["token"] = ko_token
        dict["userInfo"] = ko_userInfo
        dict["isNewUser"] = ko_isNewUser
        return dict
    }
    
    /// 从字典创建用户
    public static func ko_fromDictionary(dict: [String: Any]) -> KoUser {
        let user = KoUser()
        user.ko_userId = dict["userId"] as? String ?? ""
        user.ko_token = dict["token"] as? String ?? ""
        user.ko_userInfo = dict["userInfo"] as? [String: Any]
        user.ko_isNewUser = dict["isNewUser"] as? Bool ?? false
        return user
    }
}
