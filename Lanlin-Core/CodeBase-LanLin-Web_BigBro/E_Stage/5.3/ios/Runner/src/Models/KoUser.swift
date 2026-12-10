import Foundation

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
