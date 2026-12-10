import Foundation

public class KoUserRepository {

    private let ko_keychain: KoKeychainAdapter
    private let ko_deviceIdKey: String = "device-id"

    init(keychain: KoKeychainAdapter) {
        self.ko_keychain = keychain
    }

    func ko_getDeviceId() -> String {
        if let saved = ko_keychain.ko_read(key: ko_deviceIdKey) {
            return saved
        }
        let newId = UUID().uuidString
        ko_keychain.ko_save(value: newId, key: ko_deviceIdKey)
        return newId
    }

    func ko_saveUser(user: KoUser) {
        let storage = KoStorageAdapter.ko_shared
        storage.ko_saveString(user.ko_token, forKey: "token")
        if let info = user.ko_userInfo {
            storage.ko_save(info, forKey: "user_info")
        }

        KoApp.default.ko_token = user.ko_token
        KoApp.default.ko_user = user.ko_userInfo
        KoApp.default.ko_userId = user.ko_userId
        KoApp.default.ko_isNewUser = user.ko_isNewUser
    }

    func ko_getCurrentUser() -> KoUser? {
        let storage = KoStorageAdapter.ko_shared
        guard let token = storage.ko_loadString(forKey: "token"),
              !token.isEmpty else {
            return nil
        }
        let userInfo = storage.ko_load(forKey: "user_info") as? [String: Any]
        let userId = userInfo?["userId"] as? String ?? ""
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: false)
    }

    func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
    }

    func ko_clearUser() {
        let storage = KoStorageAdapter.ko_shared
        storage.ko_remove(forKey: "token")
        storage.ko_remove(forKey: "user_info")

        KoApp.default.ko_token = ""
        KoApp.default.ko_user = nil
        KoApp.default.ko_userId = ""
        KoApp.default.ko_isNewUser = false
    }
}
