//
//  KoConfigRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

// B2: 聚合结构封装 items 解析上下文
private struct KoItemParseContext {
    let nameDataMap: [String: Any]
    let extensionData: [String: Any]?

    init(items: [[String: Any]]) {
        let pairs = items.compactMap { item -> (String, Any)? in
            guard let name = item["name"] as? String, let data = item["data"] else { return nil }
            return (name, data)
        }
        let map = Dictionary(pairs, uniquingKeysWith: { _, last in last })
        self.nameDataMap = map
        self.extensionData = map["app_ext_data"] as? [String: Any]
    }
}

// B2: 版本化邀请 key 的聚合结构，E3-Builder 链式构建
private struct KoInviteKeyContext {
    let primary: String
    let fallback: String?

    init(versionComponents: [String]) {
        var parts = versionComponents
        while parts.count < 3 { parts.append("0") }
        let prefix = "showInvite_"
        self.primary = prefix + parts.prefix(3).joined(separator: "_")
        self.fallback = (parts[2] == "0") ? (prefix + parts.prefix(2).joined(separator: "_")) : nil
    }

    /// 从候选数据中解析出邀请开关值
    func ko_resolveValue(from data: [String: Any]) -> String? {
        if let v = data[primary] as? String { return v }
        if let fb = fallback, let v = data[fb] as? String { return v }
        return nil
    }
}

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
        // C2-适配器: 将原始 config 适配为 KoItemParseContext，再分派写入
        guard let items = config["items"] as? [[String: Any]] else { return }
        let ctx = KoItemParseContext(items: items)
        ko_publishStandardItemFields(ctx.nameDataMap)
        guard let extData = ctx.extensionData else { return }
        if let url = extData["webIndexUrl"] as? String {
            KoApp.default.ko_webIndexUrl = url
        }

        let dynamicPrefix = KoApp.default.ko_pkg + ":"
        for (key, value) in extData {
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

        ko_applyInviteFlagsIfNeeded(extensionData: extData)
    }

    func ko_publishStandardItemFields(_ map: [String: Any]) {
        // A1-条件分支树: 通过字段标识树形分派写入，消除命令式连续赋值
        let app = KoApp.default
        let fields = ["rc_area_code", "app_fb_id", "app_fb_client_token", "attribution_sdk", "google_translation_key"]
        fields.forEach { field in
            let val = (map[field] as? String) ?? ""
            switch field {
            case "rc_area_code": app.ko_rc_area_code = val
            case "app_fb_id": app.ko_configFbId = val
            case "app_fb_client_token": app.ko_configFbToken = val
            case "attribution_sdk": app.ko_attribution_sdk = val
            default: app.ko_googleKey = val
            }
        }
    }

    func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        // B2+E3: 通过 KoInviteKeyContext 聚合结构统一解析邀请开关值
        let keyCtx = ko_buildInviteKeyContext()
        guard keyCtx.ko_resolveValue(from: extensionData) == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    /// 构建当前版本对应的邀请 key 上下文
    func ko_buildInviteKeyContext() -> KoInviteKeyContext {
        let raw = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        return KoInviteKeyContext(versionComponents: raw.components(separatedBy: "."))
    }
}

extension KoConfigRepository: KoConfigRepositoryMutatingPort {}
