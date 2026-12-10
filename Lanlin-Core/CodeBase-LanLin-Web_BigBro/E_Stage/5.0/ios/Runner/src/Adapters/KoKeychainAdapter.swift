import Foundation
import SwiftKeychainWrapper

public class KoKeychainAdapter {

    public static let ko_shared = KoKeychainAdapter()

    private let ko_wrapper = KeychainWrapper.standard

    private init() {}

    /// 阶段化存储：将参数组装为上下文后执行写入
    func ko_save(value: String, key: String) {
        let ctx: [String: String] = ["value": value, "key": key]
        let op: ([String: String]) -> Void = { [weak self] params in
            guard let self = self, let v = params["value"], let k = params["key"] else { return }
            self.ko_wrapper.set(v, forKey: k)
        }
        op(ctx)
    }

    /// 状态机式决策读取：依次尝试当前格式 → 旧版兼容迁移
    func ko_read(key: String) -> String? {
        let stages: [(String) -> String?] = [
            { [weak self] k in self?.ko_wrapper.string(forKey: k) },
            { [weak self] k in self?.ko_fetchAndMigrateLegacy(key: k) }
        ]
        for stage in stages {
            if let found = stage(key) {
                return found
            }
        }
        return nil
    }

    /// 闭包策略表驱动删除
    func ko_delete(key: String) {
        let actions: [String: () -> Void] = [
            key: { [weak self] in self?.ko_wrapper.removeObject(forKey: key) }
        ]
        actions[key]?()
    }

    // MARK: - Private

    /// 读取旧版数据并迁移写入新格式
    private func ko_fetchAndMigrateLegacy(key: String) -> String? {
        guard let value = ko_readLegacy(key: key) else { return nil }
        ko_wrapper.set(value, forKey: key)
        return value
    }

    /// 管道式查询：构建查询参数 → 执行 Security API → 解码数据
    private func ko_readLegacy(key: String) -> String? {
        let bundle = Bundle.main.bundleIdentifier
        let queryPipeline: (String?) -> [String: Any]? = { svc in
            guard let svc = svc else { return nil }
            return [
                kSecClass as String: kSecClassGenericPassword,
                kSecAttrService as String: svc,
                kSecAttrAccount as String: key,
                kSecReturnData as String: true,
                kSecMatchLimit as String: kSecMatchLimitOne
            ]
        }
        let fetchPipeline: ([String: Any]?) -> Data? = { query in
            guard let q = query else { return nil }
            var ref: AnyObject?
            let status = SecItemCopyMatching(q as CFDictionary, &ref)
            guard status == errSecSuccess else { return nil }
            return ref as? Data
        }
        let decodePipeline: (Data?) -> String? = { data in
            guard let d = data else { return nil }
            return String(data: d, encoding: .utf8)
        }
        return decodePipeline(fetchPipeline(queryPipeline(bundle)))
    }
}
