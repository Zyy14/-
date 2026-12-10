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
        let entries = ko_collectUserEntries()
        return ko_mergeEntriesToDict(entries: entries)
    }
    
    /// 从字典创建用户
    public static func ko_fromDictionary(dict: [String: Any]) -> KoUser {
        let user = KoUser()
        user.ko_userId = ko_stringFromDict(dict: dict, key: "userId")
        user.ko_token = ko_stringFromDict(dict: dict, key: "token")
        user.ko_userInfo = ko_optionalDictFromDict(dict: dict, key: "userInfo")
        user.ko_isNewUser = (dict["isNewUser"] as? Bool) ?? false
        return user
    }
    
    private func ko_collectUserEntries() -> [(String, Any)] {
        var entries = Array<(String, Any)>()
        entries.append(("userId", ko_userId))
        entries.append(("token", ko_token))
        let emptyDict = Dictionary<String, Any>()
        entries.append(("userInfo", ko_userInfo ?? emptyDict))
        entries.append(("isNewUser", ko_isNewUser))
        return entries
    }
    
    private func ko_mergeEntriesToDict(entries: [(String, Any)]) -> [String: Any] {
        var result = Dictionary<String, Any>()
        for item in entries {
            result[item.0] = item.1
        }
        return result
    }
    
    private static func ko_stringFromDict(dict: [String: Any], key: String) -> String {
        return (dict[key] as? String) ?? ""
    }
    
    private static func ko_optionalDictFromDict(dict: [String: Any], key: String) -> [String: Any]? {
        return dict[key] as? [String: Any]
    }
}
