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
        /* 原实现保留：
        var dict: [String: Any] = [:]
        dict["userId"] = ko_userId
        dict["token"] = ko_token
        dict["userInfo"] = ko_userInfo
        dict["isNewUser"] = ko_isNewUser
        return dict
        */
        let pairs = ko_collectKeyValuePairs()
        return ko_assembleDictionary(pairs)
    }
    
    /// 从字典创建用户
    public static func ko_fromDictionary(dict: [String: Any]) -> KoUser {
        /* 原实现保留：
        let user = KoUser()
        user.ko_userId = dict["userId"] as? String ?? ""
        user.ko_token = dict["token"] as? String ?? ""
        user.ko_userInfo = dict["userInfo"] as? [String: Any]
        user.ko_isNewUser = dict["isNewUser"] as? Bool ?? false
        return user
        */
        let fields = ko_parseUserFields(dict)
        return ko_constructUser(fields)
    }
    
    // MARK: - Private Methods
    
    /// 收集键值对
    private func ko_collectKeyValuePairs() -> [[String: Any]] {
        var pairs: [[String: Any]] = []
        
        let userIdPair = ko_createPair(key: "userId", value: ko_userId)
        pairs.append(userIdPair)
        
        let tokenPair = ko_createPair(key: "token", value: ko_token)
        pairs.append(tokenPair)
        
        let infoPair = ko_createPair(key: "userInfo", value: ko_userInfo as Any)
        pairs.append(infoPair)
        
        let newUserPair = ko_createPair(key: "isNewUser", value: ko_isNewUser)
        pairs.append(newUserPair)
        
        return pairs
    }
    
    /// 创建键值对
    private func ko_createPair(key: String, value: Any) -> [String: Any] {
        var pair: [String: Any] = [:]
        pair["k"] = key
        pair["v"] = value
        return pair
    }
    
    /// 组装字典
    private func ko_assembleDictionary(_ pairs: [[String: Any]]) -> [String: Any] {
        var result: [String: Any] = [:]
        for pair in pairs {
            if let key = pair["k"] as? String, let value = pair["v"] {
                result[key] = value
            }
        }
        return result
    }
    
    /// 解析用户字段
    private static func ko_parseUserFields(_ source: [String: Any]) -> [String: Any] {
        var fields: [String: Any] = [:]
        
        let userIdValue = ko_extractValue(source, key: "userId", defaultValue: "")
        fields["uid"] = userIdValue
        
        let tokenValue = ko_extractValue(source, key: "token", defaultValue: "")
        fields["tok"] = tokenValue
        
        if let infoValue = source["userInfo"] as? [String: Any] {
            fields["inf"] = infoValue
        }
        
        let newUserValue = ko_extractValue(source, key: "isNewUser", defaultValue: false)
        fields["new"] = newUserValue
        
        return fields
    }
    
    /// 提取值
    private static func ko_extractValue<T>(_ container: [String: Any], key: String, defaultValue: T) -> T {
        if let extracted = container[key] as? T {
            return extracted
        }
        return defaultValue
    }
    
    /// 构造用户对象
    private static func ko_constructUser(_ fields: [String: Any]) -> KoUser {
        let instance = KoUser()
        
        ko_applyUserIdField(instance, fields)
        ko_applyTokenField(instance, fields)
        ko_applyUserInfoField(instance, fields)
        ko_applyNewUserField(instance, fields)
        
        return instance
    }
    
    /// 应用用户ID字段
    private static func ko_applyUserIdField(_ target: KoUser, _ data: [String: Any]) {
        if let uid = data["uid"] as? String {
            target.ko_userId = uid
        }
    }
    
    /// 应用令牌字段
    private static func ko_applyTokenField(_ target: KoUser, _ data: [String: Any]) {
        if let tok = data["tok"] as? String {
            target.ko_token = tok
        }
    }
    
    /// 应用用户信息字段
    private static func ko_applyUserInfoField(_ target: KoUser, _ data: [String: Any]) {
        if let inf = data["inf"] as? [String: Any] {
            target.ko_userInfo = inf
        }
    }
    
    /// 应用新用户字段
    private static func ko_applyNewUserField(_ target: KoUser, _ data: [String: Any]) {
        if let newFlag = data["new"] as? Bool {
            target.ko_isNewUser = newFlag
        }
    }
}
