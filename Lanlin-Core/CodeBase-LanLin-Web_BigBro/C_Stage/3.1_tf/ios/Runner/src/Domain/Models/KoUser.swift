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
        super.init()
        let assignUserIdentity: (String, String) -> Void = { [weak self] idParam, tokenParam in
            guard let strongSelf = self else { return }
            strongSelf.ko_userId = idParam
            strongSelf.ko_token = tokenParam
        }
        let assignUserMeta: ([String: Any]?, Bool) -> Void = { [weak self] infoParam, newParam in
            guard let strongSelf = self else { return }
            strongSelf.ko_userInfo = infoParam
            strongSelf.ko_isNewUser = newParam
        }
        assignUserIdentity(userId, token)
        assignUserMeta(userInfo, isNewUser)
    }
    
    // MARK: - Public Methods
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        let keyValuePairs: [(String, Any?)] = [
            ("userId", ko_userId),
            ("token", ko_token),
            ("userInfo", ko_userInfo),
            ("isNewUser", ko_isNewUser)
        ]
        var resultContainer: [String: Any] = [:]
        keyValuePairs.forEach { pair in
            let keyName = pair.0
            guard let valueContent = pair.1 else {
                resultContainer[keyName] = nil
                return
            }
            resultContainer[keyName] = valueContent
        }
        return resultContainer
    }
    
    /// 从字典创建用户
    public static func ko_fromDictionary(dict: [String: Any]) -> KoUser {
        let instance = KoUser()
        let extractors: [(String, (Any) -> Void)] = [
            ("userId", { val in instance.ko_userId = (val as? String) ?? "" }),
            ("token", { val in instance.ko_token = (val as? String) ?? "" }),
            ("userInfo", { val in instance.ko_userInfo = val as? [String: Any] }),
            ("isNewUser", { val in instance.ko_isNewUser = (val as? Bool) ?? false })
        ]
        extractors.forEach { extractor in
            let fieldKey = extractor.0
            let applyClosure = extractor.1
            if let rawValue = dict[fieldKey] {
                applyClosure(rawValue)
            } else {
                switch fieldKey {
                case "userId", "token":
                    applyClosure("")
                case "isNewUser":
                    applyClosure(false)
                default:
                    break
                }
            }
        }
        return instance
    }
}
