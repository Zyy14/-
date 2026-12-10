//
//  KoKeychain.swift
//  Runner
//
//  钥匙串：委托 KeychainAccess，保持与原 SecItem 相同的 service（bundle id）与 account（key）。
//

import Foundation
import KeychainAccess

/// 钥匙串操作配置
private struct KoKeychainOperation {
    let key: String
    let value: String?
    let action: String
}

/// 钥匙串管理器
public class KoKeychain {

    private var ko_keychain: Keychain {
        Keychain(service: Bundle.main.bundleIdentifier ?? "default.service")
    }

    /// 执行钥匙串操作分发
    private func ko_dispatch(_ op: KoKeychainOperation) -> String? {
        let chain = ko_keychain
        switch op.action {
        case "save":
            try? chain.remove(op.key)
            if let v = op.value { try? chain.set(v, key: op.key) }
            return nil
        case "read":
            return try? chain.getString(op.key)
        default:
            try? chain.remove(op.key)
            return nil
        }
    }

    /// 保存数据到钥匙串（与原实现一致：先删后写，避免重复项）
    public func ko_save(value: String, key: String) {
        _ = ko_dispatch(KoKeychainOperation(key: key, value: value, action: "save"))
    }

    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        ko_dispatch(KoKeychainOperation(key: key, value: nil, action: "read"))
    }

    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        _ = ko_dispatch(KoKeychainOperation(key: key, value: nil, action: "delete"))
    }
}
