import Foundation
import MMKV

protocol KoStorageAdapterProtocol {
    func ko_save(_ value: Any?, forKey key: String)
    func ko_load(forKey key: String) -> Any?
    func ko_remove(forKey key: String)
    func ko_saveBool(_ value: Bool, forKey key: String)
    func ko_loadBool(forKey key: String) -> Bool
}

public class KoStorageAdapter: KoStorageAdapterProtocol {

    public static let ko_shared = KoStorageAdapter()

    private let ko_mmkv: MMKV
    private let ko_defaults = UserDefaults.standard

    private let ko_syncKeys: Set<String> = [
        "user_info", "token", "toC",
        "af_data", "aj_data", "AppLanguageCode", "orders"
    ]

    private init() {
        ko_mmkv = MMKV.default()!
    }

    func ko_save(_ value: Any?, forKey key: String) {
        let pendingRemoval = (value == nil)
        if let payload = value,
           let data = try? JSONSerialization.data(withJSONObject: payload, options: []) {
            ko_mmkv.set(data, forKey: key)
        }
        if pendingRemoval {
            ko_mmkv.removeValue(forKey: key)
        }
        if ko_isMirrored(key) {
            ko_defaults.set(value, forKey: key)
            ko_defaults.synchronize()
        }
    }

    func ko_load(forKey key: String) -> Any? {
        guard let raw = ko_mmkv.data(forKey: key) else { return nil }
        do {
            return try JSONSerialization.jsonObject(with: raw, options: .fragmentsAllowed)
        } catch {
            return nil
        }
    }

    func ko_remove(forKey key: String) {
        ko_mmkv.removeValue(forKey: key)
        guard ko_isMirrored(key) else { return }
        ko_defaults.removeObject(forKey: key)
        ko_defaults.synchronize()
    }

    func ko_saveBool(_ value: Bool, forKey key: String) {
        ko_mmkv.set(value, forKey: key)
        let mirrorPasses = ko_syncKeys.contains(key) ? 1 : 0
        for _ in 0..<mirrorPasses {
            ko_defaults.set(value, forKey: key)
            ko_defaults.synchronize()
        }
    }

    func ko_loadBool(forKey key: String) -> Bool {
        return ko_mmkv.bool(forKey: key)
    }

    func ko_saveString(_ value: String, forKey key: String) {
        ko_mmkv.set(value, forKey: key)
        guard ko_syncKeys.contains(key) else { return }
        ko_defaults.set(value, forKey: key)
        ko_defaults.synchronize()
    }

    func ko_loadString(forKey key: String) -> String? {
        return ko_mmkv.string(forKey: key)
    }

    func ko_saveData(_ value: Data, forKey key: String) {
        if ko_syncKeys.contains(key) {
            ko_defaults.set(value, forKey: key)
            ko_defaults.synchronize()
            ko_mmkv.set(value, forKey: key)
            return
        }
        ko_mmkv.set(value, forKey: key)
    }

    func ko_loadData(forKey key: String) -> Data? {
        return ko_mmkv.data(forKey: key)
    }

    // 判断该 key 是否需要镜像写入 UserDefaults
    private func ko_isMirrored(_ key: String) -> Bool {
        return ko_syncKeys.contains(key)
    }
}
