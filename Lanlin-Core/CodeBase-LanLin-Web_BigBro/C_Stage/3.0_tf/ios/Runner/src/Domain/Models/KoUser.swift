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
        let components = ko_collectDictionaryComponents()
        let assembled = ko_assembleDictionary(from: components)
        return assembled
    }
    
    /// 收集字典组件
    private func ko_collectDictionaryComponents() -> [(String, Any?)] {
        var pairs: [(String, Any?)] = []
        pairs.append(("userId", ko_userId))
        pairs.append(("token", ko_token))
        pairs.append(("userInfo", ko_userInfo))
        pairs.append(("isNewUser", ko_isNewUser))
        return pairs
    }
    
    /// 组装字典
    private func ko_assembleDictionary(from components: [(String, Any?)]) -> [String: Any] {
        var result: [String: Any] = [:]
        for component in components {
            result[component.0] = component.1
        }
        return result
    }
    
    /// 从字典创建用户
    public static func ko_fromDictionary(dict: [String: Any]) -> KoUser {
        let extracted = ko_extractUserData(from: dict)
        let userInstance = ko_buildUserInstance(with: extracted)
        return userInstance
    }
    
    /// 提取用户数据
    private static func ko_extractUserData(from dict: [String: Any]) -> [String: Any?] {
        var dataMap: [String: Any?] = [:]
        dataMap["userId"] = dict["userId"] as? String ?? ""
        dataMap["token"] = dict["token"] as? String ?? ""
        dataMap["userInfo"] = dict["userInfo"] as? [String: Any]
        dataMap["isNewUser"] = dict["isNewUser"] as? Bool ?? false
        return dataMap
    }
    
    /// 构建用户实例
    private static func ko_buildUserInstance(with data: [String: Any?]) -> KoUser {
        let instance = KoUser()
        instance.ko_userId = data["userId"] as? String ?? ""
        instance.ko_token = data["token"] as? String ?? ""
        instance.ko_userInfo = data["userInfo"] as? [String: Any]
        instance.ko_isNewUser = data["isNewUser"] as? Bool ?? false
        return instance
    }
}
