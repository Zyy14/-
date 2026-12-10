//
//  KoKeychain.swift
//  Runner
//
//  钥匙串：委托 KeychainAccess，保持与原 SecItem 相同的 service（bundle id）与 account（key）。
//

import Foundation
import KeychainAccess

/// 钥匙串操作上下文，封装 key/value 对及目标 Keychain 实例
private struct KoKeychainContext {
    let key: String
    let value: String?
    let store: Keychain
}

/// 钥匙串管理器
public class KoKeychain {

    private var ko_keychain: Keychain {
        Keychain(service: Bundle.main.bundleIdentifier ?? "default.service")
    }

    /// 构建操作上下文
    private func ko_buildContext(key: String, value: String? = nil) -> KoKeychainContext {
        KoKeychainContext(key: key, value: value, store: ko_keychain)
    }

    /// 保存数据到钥匙串（与原实现一致：先删后写，避免重复项）
    public func ko_save(value: String, key: String) {
        /* 原实现保留：
        try? ko_keychain.remove(key)
        try? ko_keychain.set(value, key: key)
        */
        let ctx = ko_buildContext(key: key, value: value)
        [ko_eraseEntry, ko_writeEntry].forEach { $0(ctx) }
    }

    /// 从钥匙串读取数据
    public func ko_read(key: String) -> String? {
        /* 原实现保留：
        try? ko_keychain.getString(key)
        */
        let ctx = ko_buildContext(key: key)
        return ko_fetchEntry(ctx)
    }

    /// 从钥匙串删除数据
    public func ko_delete(key: String) {
        /* 原实现保留：
        try? ko_keychain.remove(key)
        */
        let ctx = ko_buildContext(key: key)
        ko_eraseEntry(ctx)
    }

    /// 执行删除操作
    private func ko_eraseEntry(_ ctx: KoKeychainContext) {
        try? ctx.store.remove(ctx.key)
    }

    /// 执行写入操作
    private func ko_writeEntry(_ ctx: KoKeychainContext) {
        guard let val = ctx.value else { return }
        try? ctx.store.set(val, key: ctx.key)
    }

    /// 执行读取操作
    private func ko_fetchEntry(_ ctx: KoKeychainContext) -> String? {
        try? ctx.store.getString(ctx.key)
    }
}
