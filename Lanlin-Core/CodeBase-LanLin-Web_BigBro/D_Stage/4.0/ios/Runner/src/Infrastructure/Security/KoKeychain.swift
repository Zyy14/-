//
//  KoKeychain.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import KeychainAccess

/// 钥匙串管理器（基于 KeychainAccess，与 bundle id 作为 service 域对齐历史行为）。
public class KoKeychain {

    private let ko_store = Keychain(service: Bundle.main.bundleIdentifier ?? "default.service")

    public func ko_save(value: String, key: String) {
        try? ko_store.set(value, key: key)
    }

    public func ko_read(key: String) -> String? {
        try? ko_store.getString(key)
    }

    public func ko_delete(key: String) {
        try? ko_store.remove(key)
    }
}
