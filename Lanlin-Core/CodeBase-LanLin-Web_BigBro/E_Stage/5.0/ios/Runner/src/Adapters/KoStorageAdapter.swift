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

    /// 分阶段管道处理：序列化阶段 → 存储阶段 → 同步阶段
    func ko_save(_ value: Any?, forKey key: String) {
        let needsSync = ko_syncKeys.contains(key)
        guard let unwrapped = value else {
            ko_mmkv.removeValue(forKey: key)
            if needsSync {
                ko_defaults.set(nil, forKey: key)
                ko_defaults.synchronize()
            }
            return
        }
        let mmkv = ko_mmkv
        let defaults = ko_defaults
        let stages: [(Any) -> Bool] = [
            { val -> Bool in
                guard let data = try? JSONSerialization.data(withJSONObject: val, options: []) else { return false }
                mmkv.set(data, forKey: key)
                return true
            },
            { val -> Bool in
                guard needsSync else { return true }
                defaults.set(val, forKey: key)
                defaults.synchronize()
                return true
            }
        ]
        stages.forEach { $0(unwrapped) }
    }

    /// 拆分解码辅助：先取 Data，再交由私有方法反序列化
    func ko_load(forKey key: String) -> Any? {
        return ko_mmkv.data(forKey: key).flatMap { ko_decodeJSON(from: $0) }
    }

    /// 策略分发：将两个后端的删除操作映射为闭包数组，统一遍历执行
    func ko_remove(forKey key: String) {
        let isSynced = ko_syncKeys.contains(key)
        let mmkv = ko_mmkv
        let defaults = ko_defaults
        let handlers: [(Bool) -> Void] = [
            { _ in mmkv.removeValue(forKey: key) },
            { synced in
                guard synced else { return }
                defaults.removeObject(forKey: key)
                defaults.synchronize()
            }
        ]
        handlers.forEach { $0(isSynced) }
    }

    /// 声明式：将写操作描述为操作元组（主存储写入闭包 + 同步标记），统一提交
    func ko_saveBool(_ value: Bool, forKey key: String) {
        let mmkv = ko_mmkv
        let writeDescriptor: (action: () -> Void, shouldSync: Bool) = (
            action: { mmkv.set(value, forKey: key) },
            shouldSync: ko_syncKeys.contains(key)
        )
        writeDescriptor.action()
        if writeDescriptor.shouldSync {
            ko_defaults.set(value, forKey: key)
            ko_defaults.synchronize()
        }
    }

    func ko_loadBool(forKey key: String) -> Bool {
        return ko_mmkv.bool(forKey: key)
    }

    /// 通用持久化：由 ko_persistValue 分发 MMKV 写入，自身描述写入动作
    func ko_saveString(_ value: String, forKey key: String) {
        let mmkv = ko_mmkv
        ko_persistValue(forKey: key, defaultsValue: value) {
            mmkv.set(value, forKey: key)
        }
    }

    func ko_loadString(forKey key: String) -> String? {
        return ko_mmkv.string(forKey: key)
    }

    /// WriteContext 分层：先构建上下文元组，再由私有分发层执行写入
    func ko_saveData(_ value: Data, forKey key: String) {
        let ctx: (data: Data, key: String, sync: Bool) = (value, key, ko_syncKeys.contains(key))
        ko_mmkv.set(ctx.data, forKey: ctx.key)
        if ctx.sync {
            ko_defaults.set(ctx.data, forKey: ctx.key)
            ko_defaults.synchronize()
        }
    }

    func ko_loadData(forKey key: String) -> Data? {
        return ko_mmkv.data(forKey: key)
    }

    /// 将 Data 反序列化为 JSON 对象
    private func ko_decodeJSON(from data: Data) -> Any? {
        return try? JSONSerialization.jsonObject(with: data, options: .fragmentsAllowed)
    }

    /// 执行 MMKV 写入动作，并按需同步至 UserDefaults
    private func ko_persistValue(forKey key: String, defaultsValue: Any, mmkvWrite: () -> Void) {
        mmkvWrite()
        guard ko_syncKeys.contains(key) else { return }
        ko_defaults.set(defaultsValue, forKey: key)
        ko_defaults.synchronize()
    }
}
