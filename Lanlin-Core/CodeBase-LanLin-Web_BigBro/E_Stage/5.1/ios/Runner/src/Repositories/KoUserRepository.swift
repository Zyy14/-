import Foundation

public class KoUserRepository {

    private let ko_keychain: KoKeychainAdapter
    private let ko_deviceIdKey: String = "device-id"

    init(keychain: KoKeychainAdapter) {
        self.ko_keychain = keychain
    }

    func ko_getDeviceId() -> String {
        return ko_keychain.ko_read(key: ko_deviceIdKey) ?? ko_mintDeviceId()
    }

    // 生成并持久化新设备标识
    private func ko_mintDeviceId() -> String {
        let freshId = UUID().uuidString
        ko_keychain.ko_save(value: freshId, key: ko_deviceIdKey)
        return freshId
    }

    func ko_saveUser(user: KoUser) {
        let storage = KoStorageAdapter.ko_shared
        let operations: [() -> Void] = [
            { storage.ko_saveString(user.ko_token, forKey: "token") },
            { if let info = user.ko_userInfo { storage.ko_save(info, forKey: "user_info") } },
            { KoApp.default.ko_token = user.ko_token },
            { KoApp.default.ko_user = user.ko_userInfo },
            { KoApp.default.ko_userId = user.ko_userId },
            { KoApp.default.ko_isNewUser = user.ko_isNewUser }
        ]
        operations.forEach { $0() }
    }

    func ko_getCurrentUser() -> KoUser? {
        let storage = KoStorageAdapter.ko_shared
        return storage.ko_loadString(forKey: "token")
            .flatMap { token -> KoUser? in
                guard !token.isEmpty else { return nil }
                let userInfo = storage.ko_load(forKey: "user_info") as? [String: Any]
                let userId = userInfo?["userId"] as? String ?? ""
                return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: false)
            }
    }

    func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
    }

    func ko_clearUser() {
        let storage = KoStorageAdapter.ko_shared
        ["token", "user_info"].forEach { storage.ko_remove(forKey: $0) }
        ko_resetGlobalUserState()
    }

    // 重置全局用户态
    private func ko_resetGlobalUserState() {
        let app = KoApp.default
        app.ko_token = ""
        app.ko_user = nil
        app.ko_userId = ""
        app.ko_isNewUser = false
    }
}
