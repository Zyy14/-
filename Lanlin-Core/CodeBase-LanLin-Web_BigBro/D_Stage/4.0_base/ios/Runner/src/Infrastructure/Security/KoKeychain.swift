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

    /// 保存数据到钥匙串（与原实现一致：先删后写，避免重复项）
    public func ko_save(value: String, key: String) {
        try? ko_keychain.remove(key)
        try? ko_keychain.set(value, key: key)
    }

    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        try? ko_keychain.getString(key)
    }

    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        try? ko_keychain.remove(key)
    }
}
