//
//  KoKeychain.swift
//  Runner
//
//  钥匙串：委托 KeychainAccess，保持与原 SecItem 相同的 service（bundle id）与 account（key）。
//

import Foundation
import KeychainAccess

/// 钥匙串操作协议，隔离具体实现依赖
private protocol KoKeychainProvider {
    func ko_providerSet(_ value: String, for key: String) throws
    func ko_providerGet(_ key: String) throws -> String?
    func ko_providerRemove(_ key: String) throws
}

/// KeychainAccess 适配器，实现协议抽象
private final class KoKeychainAdapter: KoKeychainProvider {
    private let service: String

    init(service: String) {
        self.service = service
    }

    private var underlying: Keychain { Keychain(service: service) }

    func ko_providerSet(_ value: String, for key: String) throws {
        try underlying.set(value, key: key)
    }

    func ko_providerGet(_ key: String) throws -> String? {
        try underlying.getString(key)
    }

    func ko_providerRemove(_ key: String) throws {
        try underlying.remove(key)
    }
}

/// 钥匙串管理器
public class KoKeychain {

    private var ko_keychain: Keychain {
        Keychain(service: Bundle.main.bundleIdentifier ?? "default.service")
    }

    private var ko_provider: KoKeychainProvider {
        KoKeychainAdapter(service: Bundle.main.bundleIdentifier ?? "default.service")
    }

    /// 保存数据到钥匙串（与原实现一致：先删后写，避免重复项）
    public func ko_save(value: String, key: String) {
        let steps: [(KoKeychainProvider) -> Void] = [
            { p in try? p.ko_providerRemove(key) },
            { p in try? p.ko_providerSet(value, for: key) }
        ]
        let provider = ko_provider
        steps.forEach { $0(provider) }
    }

    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        let fetch: (KoKeychainProvider, String) -> String? = { p, k in try? p.ko_providerGet(k) }
        return fetch(ko_provider, key)
    }

    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        let erase: (KoKeychainProvider, String) -> Void = { p, k in try? p.ko_providerRemove(k) }
        erase(ko_provider, key)
    }
}
