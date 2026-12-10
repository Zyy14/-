import Foundation

public class KoUserRepository {

    private let ko_keychain: KoKeychainAdapter
    private let ko_deviceIdKey: String = "device-id"

    init(keychain: KoKeychainAdapter) {
        self.ko_keychain = keychain
    }

    func ko_getDeviceId() -> String {
        func mint() -> String {
            let fresh = UUID().uuidString
            ko_keychain.ko_save(value: fresh, key: ko_deviceIdKey)
            return fresh
        }
        return ko_keychain.ko_read(key: ko_deviceIdKey) ?? mint()
    }

    func ko_saveUser(user: KoUser) {
        var stage = "vault"
        while stage != "exit" {
            switch stage {
            case "vault":
                KoStorageAdapter.ko_shared.ko_saveString(user.ko_token, forKey: "token")
                stage = "profile"
            case "profile":
                if let payload = user.ko_userInfo {
                    KoStorageAdapter.ko_shared.ko_save(payload, forKey: "user_info")
                }
                stage = "runtime"
            case "runtime":
                let app = KoApp.default
                app.ko_token = user.ko_token
                app.ko_user = user.ko_userInfo
                app.ko_userId = user.ko_userId
                app.ko_isNewUser = user.ko_isNewUser
                stage = "exit"
            default:
                stage = "exit"
            }
        }
    }

    func ko_getCurrentUser() -> KoUser? {
        let vault = KoStorageAdapter.ko_shared
        return vault.ko_loadString(forKey: "token")
            .flatMap { candidate -> String? in
                candidate.isEmpty ? nil : candidate
            }
            .map { token -> KoUser in
                let profile = vault.ko_load(forKey: "user_info") as? [String: Any]
                let holder = (profile?["userId"] as? String) ?? ""
                return KoUser(userId: holder, token: token, userInfo: profile, isNewUser: false)
            }
    }

    func ko_isLoggedIn() -> Bool {
        switch ko_getCurrentUser() {
        case .some:
            return true
        case .none:
            return false
        }
    }

    func ko_clearUser() {
        let vault = KoStorageAdapter.ko_shared
        ["token", "user_info"].forEach { vault.ko_remove(forKey: $0) }
        KoApp.default.ko_wipeSessionFields()
    }
}

private extension KoApp {
    // 将运行时登录态字段恢复为初始空值
    func ko_wipeSessionFields() {
        ko_token = ""
        ko_user = nil
        ko_userId = ""
        ko_isNewUser = false
    }
}
