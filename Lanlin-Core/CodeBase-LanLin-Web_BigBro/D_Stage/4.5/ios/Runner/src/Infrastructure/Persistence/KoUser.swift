//
//  KoUser.swift
//  Runner
//
//  登录会话领域模型：由 `KoAuthenticateUseCase` 构建，经 `KoUserSessionPort` 持久化。
//

import Foundation

/// 当前登录用户快照（token、服务端 userInfo、是否新注册用户）。
public class KoUser {

    public let ko_userId: String
    public let ko_token: String
    public let ko_userInfo: [String: Any]?
    public let ko_isNewUser: Bool

    public init(userId: String, token: String, userInfo: [String: Any]?, isNewUser: Bool) {
        self.ko_userId = userId
        self.ko_token = token
        self.ko_userInfo = userInfo
        self.ko_isNewUser = isNewUser
    }
}
