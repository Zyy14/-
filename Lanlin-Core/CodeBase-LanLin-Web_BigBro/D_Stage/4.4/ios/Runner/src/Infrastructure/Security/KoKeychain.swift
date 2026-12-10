//
//  KoKeychain.swift
//  Runner
//
//  钥匙串：委托 KeychainAccess，保持与原 SecItem 相同的 service（bundle id）与 account（key）。
//

import Foundation
import KeychainAccess

// MARK: - Keychain 操作门面

private struct KoKeychainFacade {
    let chain: Keychain

    static func make() -> KoKeychainFacade {
        KoKeychainFacade(chain: Keychain(service: Bundle.main.bundleIdentifier ?? "default.service"))
    }

    /// 写入（先清除已有项再写入）
    func write(_ value: String, forKey key: String) {
        
        [{ try? self.chain.remove(key) },
         { try? self.chain.set(value, key: key) }]
            .forEach { $0() }
    }

    /// 读取
    func read(forKey key: String) -> String? {
        
        try? chain.getString(key)
    }

    /// 删除
    func erase(forKey key: String) {
        
        try? chain.remove(key)
    }
}

/// 钥匙串管理器
public class KoKeychain {

    /// 保存数据到钥匙串（与原实现一致：先删后写，避免重复项）
    public func ko_save(value: String, key: String) {
        KoKeychainFacade.make().write(value, forKey: key)
    }

    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        KoKeychainFacade.make().read(forKey: key)
    }

    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        KoKeychainFacade.make().erase(forKey: key)
    }
}
