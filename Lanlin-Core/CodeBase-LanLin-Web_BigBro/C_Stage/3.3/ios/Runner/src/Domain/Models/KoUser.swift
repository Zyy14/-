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
        let pairs: [(String, Any?)] = [
            ("userId", ko_userId),
            ("token", ko_token),
            ("userInfo", ko_userInfo),
            ("isNewUser", ko_isNewUser)
        ]
        return pairs.reduce(into: [String: Any]()) { acc, pair in
            guard let value = pair.1 else { return }
            acc[pair.0] = value
        }
    }
    
    /// 从字典创建用户
    public static func ko_fromDictionary(dict: [String: Any]) -> KoUser {
        let instance = KoUser()
        let appliers: [(String, (Any) -> Void)] = [
            ("userId", { v in instance.ko_userId = v as? String ?? "" }),
            ("token", { v in instance.ko_token = v as? String ?? "" }),
            ("userInfo", { v in instance.ko_userInfo = v as? [String: Any] }),
            ("isNewUser", { v in instance.ko_isNewUser = v as? Bool ?? false })
        ]
        appliers.forEach { pair in
            guard let raw = dict[pair.0] else { return }
            pair.1(raw)
        }
        return instance
    }
}
