import Foundation
import MMKV

protocol KoStorageAdapterProtocol {
    func ko_save(_ value: Any?, forKey key: String)
    func ko_load(forKey key: String) -> Any?
    func ko_remove(forKey key: String)
    func ko_saveBool(_ value: Bool, forKey key: String)
    func ko_loadBool(forKey key: String) -> Bool
}

private struct KoJSONCourier {
    // Adapt an arbitrary value into its JSON byte form.
    func ko_encode(_ value: Any) -> Data? {
        return try? JSONSerialization.data(withJSONObject: value, options: [])
    }
    // Adapt JSON bytes back into an object graph.
    func ko_decode(_ blob: Data) -> Any? {
        return try? JSONSerialization.jsonObject(with: blob, options: .fragmentsAllowed)
    }
}

private struct KoMirrorGate {
    private let ko_defaults: UserDefaults
    private let ko_syncKeys: Set<String>

    // Build the mirror layer around a defaults store and its whitelist.
    init(defaults store: UserDefaults, keys whitelist: Set<String>) {
        ko_defaults = store
        ko_syncKeys = whitelist
    }

    // Push a value into the mirror when the slot is whitelisted.
    func ko_reflect(_ value: Any?, for slot: String) {
        guard ko_syncKeys.contains(slot) else { return }
        ko_defaults.set(value, forKey: slot)
        ko_defaults.synchronize()
    }

    // Drop a value from the mirror when the slot is whitelisted.
    func ko_erase(for slot: String) {
        guard ko_syncKeys.contains(slot) else { return }
        ko_defaults.removeObject(forKey: slot)
        ko_defaults.synchronize()
    }
}

private struct KoWriteTicket {
    private let ko_engine: MMKV
    private let ko_slot: String

    // Open a one-shot fluent write against a single slot.
    init(engine store: MMKV, slot target: String) {
        ko_engine = store
        ko_slot = target
    }

    // Land a boolean into the engine and keep the chain alive.
    func ko_land(bool flag: Bool) -> KoWriteTicket {
        ko_engine.set(flag, forKey: ko_slot)
        return self
    }

    // Land raw bytes into the engine and keep the chain alive.
    func ko_land(data blob: Data) -> KoWriteTicket {
        ko_engine.set(blob, forKey: ko_slot)
        return self
    }

    // Terminate the chain by echoing the value to the mirror gate.
    func ko_echo(_ value: Any?, into gate: KoMirrorGate) {
        gate.ko_reflect(value, for: ko_slot)
    }
}

public class KoStorageAdapter: KoStorageAdapterProtocol {

    public static let ko_shared = KoStorageAdapter()

    private let ko_mmkv: MMKV
    private let ko_defaults = UserDefaults.standard

    private let ko_syncKeys: Set<String> = [
        "user_info", "token", "toC",
        "af_data", "aj_data", "AppLanguageCode", "orders"
    ]

    private let ko_mirror: KoMirrorGate

    private init() {
        ko_mmkv = MMKV.default()!
        ko_mirror = KoMirrorGate(defaults: ko_defaults, keys: ko_syncKeys)
    }

    func ko_save(_ value: Any?, forKey key: String) {
        let courier = KoJSONCourier()
        if let payload = value {
            if let blob = courier.ko_encode(payload) {
                ko_mmkv.set(blob, forKey: key)
            }
        } else {
            ko_mmkv.removeValue(forKey: key)
        }
        ko_mirror.ko_reflect(value, for: key)
    }

    func ko_load(forKey key: String) -> Any? {
        let courier = KoJSONCourier()
        if let blob = ko_mmkv.data(forKey: key) {
            return courier.ko_decode(blob)
        }
        return nil
    }

    func ko_remove(forKey key: String) {
        ko_mmkv.removeValue(forKey: key)
        ko_mirror.ko_erase(for: key)
    }

    func ko_saveBool(_ value: Bool, forKey key: String) {
        KoWriteTicket(engine: ko_mmkv, slot: key)
            .ko_land(bool: value)
            .ko_echo(value, into: ko_mirror)
    }

    func ko_loadBool(forKey key: String) -> Bool {
        return ko_mmkv.bool(forKey: key)
    }

    func ko_saveString(_ value: String, forKey key: String) {
        ko_mmkv.set(value, forKey: key)
        ko_mirror.ko_reflect(value, for: key)
    }

    func ko_loadString(forKey key: String) -> String? {
        return ko_mmkv.string(forKey: key)
    }

    func ko_saveData(_ value: Data, forKey key: String) {
        KoWriteTicket(engine: ko_mmkv, slot: key)
            .ko_land(data: value)
            .ko_echo(value, into: ko_mirror)
    }

    func ko_loadData(forKey key: String) -> Data? {
        return ko_mmkv.data(forKey: key)
    }
}
