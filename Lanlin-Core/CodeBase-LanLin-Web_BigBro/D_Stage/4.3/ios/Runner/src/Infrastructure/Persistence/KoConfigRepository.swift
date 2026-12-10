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
        let handlers: [(String, ([String: Any]) -> Void)] = [
            ("webIndexUrl", { ext in
                if let url = ext["webIndexUrl"] as? String {
                    KoApp.default.ko_webIndexUrl = url
                }
            }),
            ("__invite__", { [unowned self] ext in
                self.ko_applyInviteFlagsIfNeeded(extensionData: ext)
            })
        ]
        guard let extensionData = map["app_ext_data"] as? [String: Any] else { return }
        handlers.forEach { $0.1(extensionData) }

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
        return items.compactMap { item -> (String, Any)? in
            guard let name = item["name"] as? String, let data = item["data"] else { return nil }
            return (name, data)
        }.reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
    }

    func ko_publishStandardItemFields(_ map: [String: Any]) {
        let fieldWriters: [(String, (KoApp, String) -> Void)] = [
            ("rc_area_code",          { app, v in app.ko_rc_area_code = v }),
            ("app_fb_id",             { app, v in app.ko_configFbId = v }),
            ("app_fb_client_token",   { app, v in app.ko_configFbToken = v }),
            ("attribution_sdk",       { app, v in app.ko_attribution_sdk = v }),
            ("google_translation_key",{ app, v in app.ko_googleKey = v }),
        ]
        let app = KoApp.default
        fieldWriters.forEach { key, writer in
            writer(app, (map[key] as? String) ?? "")
        }
    }

    func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        let candidateKeys = ko_inviteCandidateKeys()
        let matched = candidateKeys.first { (extensionData[$0] as? String) == "1" }
        guard matched != nil else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    /// 生成邀请开关候选 key 列表（主 key 优先，备用 key 次之）
    func ko_inviteCandidateKeys() -> [String] {
        let raw = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        let parts = raw.components(separatedBy: ".") + Array(repeating: "0", count: max(0, 3 - raw.components(separatedBy: ".").count))
        let prefix = "showInvite_"
        let key3 = prefix + parts.prefix(3).joined(separator: "_")
        return [key3] + (parts.prefix(3).last == "0" ? [prefix + parts.prefix(2).joined(separator: "_")] : [])
    }
}

extension KoConfigRepository: KoConfigRepositoryMutatingPort {}
