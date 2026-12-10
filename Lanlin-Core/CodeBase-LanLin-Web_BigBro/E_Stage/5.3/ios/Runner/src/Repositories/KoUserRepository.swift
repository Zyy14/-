import Foundation

public class KoUserRepository {

    private let ko_keychain: KoKeychainAdapter
    private let ko_deviceIdKey: String = "device-id"
    private var ko_identifierFactory: () -> String = { UUID().uuidString }

    init(keychain: KoKeychainAdapter) {
        self.ko_keychain = keychain
    }

    func ko_getDeviceId() -> String {
        let cached = ko_keychain.ko_read(key: ko_deviceIdKey)
        let (value, shouldPersist) = cached.map { ($0, false) } ?? (ko_identifierFactory(), true)
        if shouldPersist {
            ko_keychain.ko_save(value: value, key: ko_deviceIdKey)
        }
        return value
    }

    func ko_saveUser(user: KoUser) {
        let target = KoApp.default
        let store = KoStorageAdapter.ko_shared

        let credential = user.ko_token
        store.ko_saveString(credential, forKey: "token")
        target.ko_token = credential

        target.ko_userId = user.ko_userId
        target.ko_isNewUser = user.ko_isNewUser

        switch user.ko_userInfo {
        case .some(let data):
            target.ko_user = data
            store.ko_save(data, forKey: "user_info")
        case .none:
            target.ko_user = nil
        }
    }

    func ko_getCurrentUser() -> KoUser? {
        let source = KoStorageAdapter.ko_shared
        let fetchToken: () -> String? = { source.ko_loadString(forKey: "token") }
        let fetchProfile: () -> [String: Any]? = { source.ko_load(forKey: "user_info") as? [String: Any] }

        guard let activeToken = fetchToken(), activeToken.count > 0 else {
            return nil
        }
        let profile = fetchProfile()
        var uid = ""
        if let extracted = profile?["userId"] as? String {
            uid = extracted
        }
        return KoUser(userId: uid, token: activeToken, userInfo: profile, isNewUser: false)
    }

    func ko_isLoggedIn() -> Bool {
        return ko_getCurrentUser() != nil
    }

    func ko_clearUser() {
        defer {
            KoStorageAdapter.ko_shared.ko_remove(forKey: "token")
            KoStorageAdapter.ko_shared.ko_remove(forKey: "user_info")
        }
        let runtime = KoApp.default
        runtime.ko_isNewUser = false
        runtime.ko_userId = ""
        runtime.ko_user = nil
        runtime.ko_token = ""
    }
}
