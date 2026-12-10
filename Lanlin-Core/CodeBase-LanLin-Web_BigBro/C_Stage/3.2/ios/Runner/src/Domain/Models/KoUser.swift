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
        var resultMap: [String: Any] = [:]
        
        let userIdValue = ko_userId
        resultMap["userId"] = userIdValue
        
        let tokenValue = ko_token
        resultMap["token"] = tokenValue
        
        if let infoData = ko_userInfo {
            resultMap["userInfo"] = infoData
        } else {
            resultMap["userInfo"] = nil
        }
        
        let newUserFlag = ko_isNewUser
        resultMap["isNewUser"] = newUserFlag
        
        return resultMap
    }
    
    /// 从字典创建用户
    public static func ko_fromDictionary(dict: [String: Any]) -> KoUser {
        let userInstance = KoUser()
        
        if let extractedUserId = dict["userId"] as? String {
            userInstance.ko_userId = extractedUserId
        } else {
            userInstance.ko_userId = ""
        }
        
        if let extractedToken = dict["token"] as? String {
            userInstance.ko_token = extractedToken
        } else {
            userInstance.ko_token = ""
        }
        
        let parsedUserInfo = dict["userInfo"] as? [String: Any]
        userInstance.ko_userInfo = parsedUserInfo
        
        if let extractedNewUserFlag = dict["isNewUser"] as? Bool {
            userInstance.ko_isNewUser = extractedNewUserFlag
        } else {
            userInstance.ko_isNewUser = false
        }
        
        return userInstance
    }
}
