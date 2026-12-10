//
//  KoKeychain.swift
//  Runner
//
//  钥匙串：委托 KeychainAccess，保持与原 SecItem 相同的 service（bundle id）与 account（key）。
//

import Foundation
import KeychainAccess

/// 钥匙串管理器
public class KoKeychain {

    private var ko_keychain: Keychain {
        Keychain(service: Bundle.main.bundleIdentifier ?? "default.service")
    }

    /// 构建当前 bundle 对应的 Keychain 实例
    private func ko_keychainForCurrentBundle() -> Keychain {
        let service = Bundle.main.bundleIdentifier ?? "default.service"
        return Keychain(service: service)
    }

    /// 保存数据到钥匙串（与原实现一致：先删后写，避免重复项）
    public func ko_save(value: String, key: String) {
        let chain = ko_keychainForCurrentBundle()
        let isKeyValid = !key.isEmpty
        if isKeyValid {
            let cleared = (try? chain.remove(key)) != nil || true
            if cleared {
                try? chain.set(value, key: key)
            }
        } else {
            try? chain.remove(key)
            try? chain.set(value, key: key)
        }
    }

    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        let chain = ko_keychainForCurrentBundle()
        guard !key.isEmpty else {
            return try? chain.getString(key)
        }
        let result = try? chain.getString(key)
        return result
    }

    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        let chain = ko_keychainForCurrentBundle()
        let existing = try? chain.getString(key)
        if existing != nil {
            try? chain.remove(key)
        } else {
            try? chain.remove(key)
        }
    }
}
