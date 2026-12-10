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
        
        var collector: [String: Any] = [:]
        ko_appendUserIdentifier(to: &collector)
        ko_appendUserCredential(to: &collector)
        ko_appendUserMetadata(to: &collector)
        return collector
    }
    
    /// 从字典创建用户
    public static func ko_fromDictionary(dict: [String: Any]) -> KoUser {
        
        let instance = KoUser()
        let fieldHandlers: [(String, (KoUser, Any?) -> Void)] = [
            ("userId", { target, value in target.ko_userId = (value as? String) ?? "" }),
            ("token", { target, value in target.ko_token = (value as? String) ?? "" }),
            ("userInfo", { target, value in target.ko_userInfo = value as? [String: Any] }),
            ("isNewUser", { target, value in target.ko_isNewUser = (value as? Bool) ?? false })
        ]
        for handler in fieldHandlers {
            let fieldValue = dict[handler.0]
            handler.1(instance, fieldValue)
        }
        return instance
    }
    
    // MARK: - Private Helpers
    
    /// 添加用户标识到字典
    private func ko_appendUserIdentifier(to container: inout [String: Any]) {
        container["userId"] = ko_userId
    }
    
    /// 添加用户凭证到字典
    private func ko_appendUserCredential(to container: inout [String: Any]) {
        container["token"] = ko_token
    }
    
    /// 添加用户元数据到字典
    private func ko_appendUserMetadata(to container: inout [String: Any]) {
        container["userInfo"] = ko_userInfo
        container["isNewUser"] = ko_isNewUser
    }
}
