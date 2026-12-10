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

    func ko_applyItemsFromConfig(_ config: [String: Any]) {
        
        guard let items = config["items"] as? [[String: Any]] else { return }
        let map = ko_nameDataMap(from: items)
        ko_publishStandardItemFields(map)
        guard let extensionData = map["app_ext_data"] as? [String: Any] else { return }
        let stages: [(([String: Any]) -> Void)] = [
            { ext in
                if let url = ext["webIndexUrl"] as? String {
                    KoApp.default.ko_webIndexUrl = url
                }
            },
            { [self] ext in
                ko_applyInviteFlagsIfNeeded(extensionData: ext)
            }
        ]
        stages.forEach { $0(extensionData) }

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
    }

    func ko_nameDataMap(from items: [[String: Any]]) -> [String: Any] {
        var map = [String: Any]()
        for item in items {
            if let name = item["name"] as? String, let data = item["data"] {
                map[name] = data
            }
        }
        return map
    }

    /// 声明式绑定表驱动标准字段写入
    func ko_publishStandardItemFields(_ map: [String: Any]) {
        
        let app = KoApp.default
        let bindings: [(String, (String) -> Void)] = [
            ("rc_area_code",          { app.ko_rc_area_code = $0 }),
            ("app_fb_id",             { app.ko_configFbId = $0 }),
            ("app_fb_client_token",   { app.ko_configFbToken = $0 }),
            ("attribution_sdk",       { app.ko_attribution_sdk = $0 }),
            ("google_translation_key",{ app.ko_googleKey = $0 }),
        ]
        bindings.forEach { key, write in write((map[key] as? String) ?? "") }
    }

    func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        
        let versionComponents = ko_normalizedVersionComponents()
        let resolvedValue = ko_resolveInviteValue(from: extensionData, components: versionComponents)
        guard resolvedValue == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    /// 从版本字符串提取并补齐为三段的组件数组
    func ko_normalizedVersionComponents() -> [String] {
        let raw = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        var parts = raw.components(separatedBy: ".")
        while parts.count < 3 { parts.append("0") }
        return parts
    }

    /// 按优先级从扩展数据中解析 invite 开关值
    func ko_resolveInviteValue(from extensionData: [String: Any], components: [String]) -> String? {
        
        let prefix = "showInvite_"
        let primaryKey = prefix + components.prefix(3).joined(separator: "_")
        if let v = extensionData[primaryKey] as? String { return v }
        let thirdPart = components.count >= 3 ? components[2] : "0"
        guard thirdPart == "0" else { return nil }
        let fallbackKey = prefix + components.prefix(2).joined(separator: "_")
        return extensionData[fallbackKey] as? String
    }
}

extension KoConfigRepository: KoConfigRepositoryMutatingPort {}
