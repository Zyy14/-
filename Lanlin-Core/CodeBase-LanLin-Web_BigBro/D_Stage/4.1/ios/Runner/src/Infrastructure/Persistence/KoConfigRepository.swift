//
//  KoConfigRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 配置数据仓储
public class KoConfigRepository {

    private var ko_config: [String: Any]?
    private var ko_encConfig: [String: String]?
    private var ko_strategy: [String: Any]?

    public func ko_saveConfig(config: [String: Any]) {
        ko_config = config
        KoApp.default.ko_config = config
    }

    public func ko_getConfig() -> [String: Any]? {
        ko_config
    }

    public func ko_saveEncConfig(encConfig: [String: String]) {
        ko_encConfig = encConfig
        KoApp.default.ko_encConfig = encConfig
    }

    public func ko_getEncConfig() -> [String: String]? {
        ko_encConfig
    }

    public func ko_saveStrategy(strategy: [String: Any]) {
        ko_strategy = strategy
        KoApp.default.ko_strategy = strategy
    }

    public func ko_getStrategy() -> [String: Any]? {
        ko_strategy
    }

    public func ko_parseConfigItems(config: [String: Any]) {
        ko_applyItemsFromConfig(config)
    }
}

private extension KoConfigRepository {

    /// 解析 items 并分阶段写入全局配置
    func ko_applyItemsFromConfig(_ config: [String: Any]) {
        /* 原实现：
        guard let items = config["items"] as? [[String: Any]] else { return }
        let map = ko_nameDataMap(from: items)
        ko_publishStandardItemFields(map)
        guard let extensionData = map["app_ext_data"] as? [String: Any] else { return }
        if let url = extensionData["webIndexUrl"] as? String { KoApp.default.ko_webIndexUrl = url }
        ko_applyInviteFlagsIfNeeded(extensionData: extensionData)
        */
        let stages: [(([String: Any]) -> [String: Any]?)] = [
            { $0["items"] as? [[String: Any]] != nil ? $0 : nil },
        ]
        guard stages[0](config) != nil,
              let items = config["items"] as? [[String: Any]] else { return }

        let map = ko_nameDataMap(from: items)
        ko_publishStandardItemFields(map)

        let extKey = "app_ext_data"
        guard let extensionData = map[extKey] as? [String: Any] else { return }

        ko_applyWebIndexUrl(from: extensionData)

        let dynamicPrefix = KoApp.default.ko_pkg + ":"
        for (key, value) in extensionData {
            guard key.hasPrefix(dynamicPrefix),
                  let data = value as? String,
                  !data.isEmpty else { continue }
            let suffix = String(key.dropFirst(dynamicPrefix.count))
            if suffix == "app_id"               { KoApp.default.ko_appId = data }
            else if suffix == "af_key"          { KoApp.default.ko_afKey = data }
            else if suffix == "aj_token"        { KoApp.default.ko_ajToken = data }
            else if suffix == "aj_purchase_token" { KoApp.default.ko_ajPurchaseToken = data }
            else if suffix == "aj_login_token"  { KoApp.default.ko_ajLoginToken = data }
            else if suffix == "aj_register_token" { KoApp.default.ko_ajRegisterToken = data }
            else if suffix == "aj_order_token"  { KoApp.default.ko_ajCreateOrderToken = data }
            else if suffix == "privacy"         { KoApp.default.ko_privacy = data }
            else if suffix == "terms"           { KoApp.default.ko_terms = data }
        }

        ko_applyInviteFlagsIfNeeded(extensionData: extensionData)
    }

    /// 将 extensionData 中的 webIndexUrl 写入全局
    func ko_applyWebIndexUrl(from extensionData: [String: Any]) {
        let urlKey = "webIndexUrl"
        guard let url = extensionData[urlKey] as? String else { return }
        KoApp.default.ko_webIndexUrl = url
    }

    /// 将 items 数组通过函数式映射转换为 name->data 字典
    func ko_nameDataMap(from items: [[String: Any]]) -> [String: Any] {
        /* 原实现：
        var map = [String: Any]()
        for item in items {
            if let name = item["name"] as? String, let data = item["data"] {
                map[name] = data
            }
        }
        return map
        */
        return items.reduce(into: [String: Any]()) { result, item in
            guard let name = item["name"] as? String, let data = item["data"] else { return }
            result[name] = data
        }
    }

    /// 使用字段映射表批量写入标准配置项
    func ko_publishStandardItemFields(_ map: [String: Any]) {
        /* 原实现：
        KoApp.default.ko_rc_area_code = (map["rc_area_code"] as? String) ?? ""
        KoApp.default.ko_configFbId = (map["app_fb_id"] as? String) ?? ""
        KoApp.default.ko_configFbToken = (map["app_fb_client_token"] as? String) ?? ""
        KoApp.default.ko_attribution_sdk = (map["attribution_sdk"] as? String) ?? ""
        KoApp.default.ko_googleKey = (map["google_translation_key"] as? String) ?? ""
        */
        let app = KoApp.default
        let fieldWriters: [(String, (String) -> Void)] = [
            ("rc_area_code",          { app.ko_rc_area_code = $0 }),
            ("app_fb_id",             { app.ko_configFbId = $0 }),
            ("app_fb_client_token",   { app.ko_configFbToken = $0 }),
            ("attribution_sdk",       { app.ko_attribution_sdk = $0 }),
            ("google_translation_key",{ app.ko_googleKey = $0 }),
        ]
        fieldWriters.forEach { key, writer in
            writer((map[key] as? String) ?? "")
        }
    }

    /// 根据版本 key 优先级决策是否开启邀请标志
    func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        /* 原实现：
        let (primaryKey, fallbackKey) = ko_inviteConfigKeysForCurrentVersion()
        var inviteValue = extensionData[primaryKey] as? String
        if inviteValue == nil, let fallback = fallbackKey {
            inviteValue = extensionData[fallback] as? String
        }
        guard inviteValue == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
        */
        let keys = ko_inviteConfigKeysForCurrentVersion()
        let resolvedValue = ko_resolveInviteValue(from: extensionData, primaryKey: keys.primary, fallbackKey: keys.fallback)
        guard resolvedValue == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    /// 从 extensionData 按优先级取出邀请开关值
    func ko_resolveInviteValue(from extensionData: [String: Any], primaryKey: String, fallbackKey: String?) -> String? {
        if let v = extensionData[primaryKey] as? String { return v }
        guard let fallback = fallbackKey else { return nil }
        return extensionData[fallback] as? String
    }

    /// 根据当前版本号生成精确和兜底两个邀请配置 key
    func ko_inviteConfigKeysForCurrentVersion() -> (primary: String, fallback: String?) {
        /* 原实现：
        let appVersion = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        var components = appVersion.components(separatedBy: ".")
        while components.count < 3 { components.append("0") }
        let inviteKeyPrefix = "showInvite_"
        let inviteKey3 = inviteKeyPrefix + components.prefix(3).joined(separator: "_")
        let thirdComponent = components.count >= 3 ? components[2] : "0"
        let inviteKey2: String? = (thirdComponent == "0") ? (inviteKeyPrefix + components.prefix(2).joined(separator: "_")) : nil
        return (inviteKey3, inviteKey2)
        */
        let rawVersion = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        let paddedComponents = ko_paddedVersionComponents(rawVersion, minCount: 3)

        let prefix = "showInvite_"
        let primary = prefix + paddedComponents.prefix(3).joined(separator: "_")
        let fallback: String? = (paddedComponents[2] == "0")
            ? prefix + paddedComponents.prefix(2).joined(separator: "_")
            : nil

        return (primary, fallback)
    }

    /// 将版本字符串补齐到指定位数
    func ko_paddedVersionComponents(_ version: String, minCount: Int) -> [String] {
        var parts = version.components(separatedBy: ".")
        while parts.count < minCount { parts.append("0") }
        return parts
    }
}

extension KoConfigRepository: KoConfigRepositoryMutatingPort {}
