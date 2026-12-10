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
        var ops: [String: Any] = ["key": key]

        if let val = value {
            if let encoded = try? JSONSerialization.data(withJSONObject: val, options: []) {
                ops["encoded"] = encoded
            }
            ops["original"] = val
        } else {
            ops["action"] = "purge"
        }

        let resolved = ops["key"] as! String

        if let _ = ops["action"] as? String {
            ko_mmkv.removeValue(forKey: resolved)
        } else if let encoded = ops["encoded"] as? Data {
            ko_mmkv.set(encoded, forKey: resolved)
        }

        if ko_syncKeys.contains(resolved) {
            ko_defaults.set(ops["original"], forKey: resolved)
            ko_defaults.synchronize()
        }
    }

    func ko_load(forKey key: String) -> Any? {
        return ko_mmkv.data(forKey: key).flatMap { raw in
            try? JSONSerialization.jsonObject(with: raw, options: .fragmentsAllowed)
        }
    }

    func ko_remove(forKey key: String) {
        var actions: [(String, String)] = [("mmkv", key)]
        if ko_syncKeys.contains(key) {
            actions.append(("defaults", key))
        }

        for pair in actions {
            if pair.0 == "mmkv" {
                ko_mmkv.removeValue(forKey: pair.1)
            } else {
                ko_defaults.removeObject(forKey: pair.1)
            }
        }

        if actions.count > 1 {
            ko_defaults.synchronize()
        }
    }

    func ko_saveBool(_ value: Bool, forKey key: String) {
        if ko_syncKeys.contains(key) {
            ko_mmkv.set(value, forKey: key)
            ko_defaults.set(value, forKey: key)
            ko_defaults.synchronize()
        } else {
            ko_mmkv.set(value, forKey: key)
        }
    }

    func ko_loadBool(forKey key: String) -> Bool {
        return ko_mmkv.bool(forKey: key)
    }

    func ko_saveString(_ value: String, forKey key: String) {
        ko_mmkv.set(value, forKey: key)
        ko_writeToDefaults(forKey: key, value: value)
    }

    func ko_loadString(forKey key: String) -> String? {
        return ko_mmkv.string(forKey: key)
    }

    func ko_saveData(_ value: Data, forKey key: String) {
        guard ko_syncKeys.contains(key) else {
            ko_mmkv.set(value, forKey: key)
            return
        }
        ko_mmkv.set(value, forKey: key)
        ko_defaults.set(value, forKey: key)
        ko_defaults.synchronize()
    }

    func ko_loadData(forKey key: String) -> Data? {
        return ko_mmkv.data(forKey: key)
    }

    /// Sync write to UserDefaults if key requires dual-write
    private func ko_writeToDefaults(forKey key: String, value: Any?) {
        guard ko_syncKeys.contains(key) else { return }
        ko_defaults.set(value, forKey: key)
        ko_defaults.synchronize()
    }
}
