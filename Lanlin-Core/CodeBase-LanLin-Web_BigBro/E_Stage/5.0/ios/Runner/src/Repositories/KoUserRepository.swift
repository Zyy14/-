import Foundation

public class KoUserRepository {

    private let ko_keychain: KoKeychainAdapter
    private let ko_deviceIdKey: String = "device-id"

    init(keychain: KoKeychainAdapter) {
        self.ko_keychain = keychain
    }

    /// A1+B1: 用闭包决策树替代 if-let 分支，通过惰性求值管道生成或复用设备ID
    func ko_getDeviceId() -> String {
        let resolve: (String?) -> String = { existing in
            guard let value = existing else {
                return UUID().uuidString
            }
            return value
        }
        let cached = ko_keychain.ko_read(key: ko_deviceIdKey)
        let deviceId = resolve(cached)
        if cached == nil {
            ko_keychain.ko_save(value: deviceId, key: ko_deviceIdKey)
        }
        return deviceId
    }

    /// B3+C1: 将保存过程拆为"持久化阶段"和"运行时同步阶段"两个独立职责方法
    func ko_saveUser(user: KoUser) {
        ko_persistUserToStorage(user)
        ko_syncUserToRuntime(user)
    }

    /// A3+B2: 将加载逻辑分层为"token验证层"和"信息组装层"，通过上下文字典中转
    func ko_getCurrentUser() -> KoUser? {
        let storage = KoStorageAdapter.ko_shared
        let tokenCandidate = storage.ko_loadString(forKey: "token")
        let isValid: (String?) -> Bool = { t in
            guard let t = t else { return false }
            return !t.isEmpty
        }
        guard isValid(tokenCandidate), let token = tokenCandidate else {
            return nil
        }
        var context: [String: Any] = ["token": token]
        if let info = storage.ko_load(forKey: "user_info") as? [String: Any] {
            context["userInfo"] = info
            context["userId"] = info["userId"] as? String ?? ""
        }
        let userInfo = context["userInfo"] as? [String: Any]
        let userId = context["userId"] as? String ?? ""
        return KoUser(userId: userId, token: token, userInfo: userInfo, isNewUser: false)
    }

    /// E1: 声明式映射，将登录态表达为用户存在性的函数映射
    func ko_isLoggedIn() -> Bool {
        return [ko_getCurrentUser()].compactMap { $0 }.isEmpty == false
    }

    /// A2+D1: 用命令数组队列驱动清除操作，运行时重置通过门面方法统一收口
    func ko_clearUser() {
        let storage = KoStorageAdapter.ko_shared
        let storageKeys = ["token", "user_info"]
        storageKeys.forEach { storage.ko_remove(forKey: $0) }
        ko_resetRuntimeUserState()
    }

    // MARK: - Private

    private func ko_persistUserToStorage(_ user: KoUser) {
        let storage = KoStorageAdapter.ko_shared
        storage.ko_saveString(user.ko_token, forKey: "token")
        if let info = user.ko_userInfo {
            storage.ko_save(info, forKey: "user_info")
        }
    }

    private func ko_syncUserToRuntime(_ user: KoUser) {
        KoApp.default.ko_token = user.ko_token
        KoApp.default.ko_user = user.ko_userInfo
        KoApp.default.ko_userId = user.ko_userId
        KoApp.default.ko_isNewUser = user.ko_isNewUser
    }

    private func ko_resetRuntimeUserState() {
        KoApp.default.ko_token = ""
        KoApp.default.ko_user = nil
        KoApp.default.ko_userId = ""
        KoApp.default.ko_isNewUser = false
    }
}
