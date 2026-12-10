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
        let rawItems = config["items"]
        guard let items = rawItems as? [[String: Any]] else { return }

        let map = ko_nameDataMap(from: items)
        ko_publishStandardItemFields(map)

        let extRaw = map["app_ext_data"]
        guard let extensionData = extRaw as? [String: Any] else { return }

        let urlCandidate = extensionData["webIndexUrl"]
        if let url = urlCandidate as? String {
            KoApp.default.ko_webIndexUrl = url
        }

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

    /// 将 items 数组转换为 name→data 字典，使用 reduce 聚合
    func ko_nameDataMap(from items: [[String: Any]]) -> [String: Any] {
        return items.reduce(into: [String: Any]()) { acc, item in
            guard let name = item["name"] as? String, let data = item["data"] else { return }
            acc[name] = data
        }
    }

    /// 通过字段映射表批量写入标准配置字段
    func ko_publishStandardItemFields(_ map: [String: Any]) {
        let app = KoApp.default
        app.ko_rc_area_code = (map["rc_area_code"] as? String) ?? ""
        app.ko_configFbId = (map["app_fb_id"] as? String) ?? ""
        app.ko_configFbToken = (map["app_fb_client_token"] as? String) ?? ""
        app.ko_attribution_sdk = (map["attribution_sdk"] as? String) ?? ""
        app.ko_googleKey = (map["google_translation_key"] as? String) ?? ""
    }

    /// 根据版本 key 优先级决策是否启用邀请开关
    func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        let keys = ko_inviteConfigKeysForCurrentVersion()
        let resolvedValue = ko_resolveInviteValue(from: extensionData, primary: keys.primary, fallback: keys.fallback)
        guard resolvedValue == "1" else { return }

        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    /// 按优先级从扩展数据中取邀请标志值
    func ko_resolveInviteValue(from data: [String: Any], primary: String, fallback: String?) -> String? {
        if let v = data[primary] as? String {
            return v
        }
        guard let fb = fallback else { return nil }
        return data[fb] as? String
    }

    /// 通过树形决策生成当前版本对应的邀请配置 key
    func ko_inviteConfigKeysForCurrentVersion() -> (primary: String, fallback: String?) {
        let appVersion = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        let rawComponents = appVersion.components(separatedBy: ".")

        let components: [String]
        switch rawComponents.count {
        case 0: components = ["0", "0", "0"]
        case 1: components = [rawComponents[0], "0", "0"]
        case 2: components = [rawComponents[0], rawComponents[1], "0"]
        default: components = Array(rawComponents.prefix(3))
        }

        let prefix = "showInvite_"
        let primaryKey = prefix + components.joined(separator: "_")
        let thirdPart = components[2]
        let fallbackKey: String? = (thirdPart == "0") ? (prefix + components.prefix(2).joined(separator: "_")) : nil

        return (primaryKey, fallbackKey)
    }
}

extension KoConfigRepository: KoConfigRepositoryMutatingPort {}
