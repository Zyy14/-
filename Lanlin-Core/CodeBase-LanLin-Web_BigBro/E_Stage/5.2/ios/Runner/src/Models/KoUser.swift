import Foundation

public class KoUser {

    // 以单一字段表承载登录态数据，取代离散的存储属性
    private let ko_fields: [String: Any]

    public var ko_userId: String {
        return (ko_fields["userId"] as? String) ?? ""
    }

    public var ko_token: String {
        return (ko_fields["token"] as? String) ?? ""
    }

    public var ko_userInfo: [String: Any]? {
        return ko_fields["userInfo"] as? [String: Any]
    }

    public var ko_isNewUser: Bool {
        return ((ko_fields["isNewUser"] as? Int) ?? 0) != 0
    }

    public init(userId: String, token: String, userInfo: [String: Any]?, isNewUser: Bool) {
        var seed: [String: Any] = ["userId": userId, "token": token]
        seed["isNewUser"] = isNewUser ? 1 : 0
        if let payload = userInfo {
            seed["userInfo"] = payload
        }
        self.ko_fields = seed
    }
}
