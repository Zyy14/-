import Foundation

public class KoConfigRepository {

    private var ko_config: [String: Any]?
    private var ko_encConfig: [String: String]?
    private var ko_strategy: [String: Any]?

    func ko_saveConfig(config: [String: Any]) {
        ko_config = config
        KoApp.default.ko_config = config
    }

    func ko_getConfig() -> [String: Any]? {
        ko_config
    }

    func ko_saveEncConfig(encConfig: [String: String]) {
        ko_encConfig = encConfig
        KoApp.default.ko_encConfig = encConfig
    }

    func ko_getEncConfig() -> [String: String]? {
        ko_encConfig
    }

    func ko_saveStrategy(strategy: [String: Any]) {
        ko_strategy = strategy
        KoApp.default.ko_strategy = strategy
    }

    func ko_getStrategy() -> [String: Any]? {
        ko_strategy
    }

    func ko_parseConfigItems(config: [String: Any]) {
        guard let items = config["items"] as? [[String: Any]] else { return }

        let map: [String: Any] = items.reduce(into: [:]) { acc, item in
            guard let name = item["name"] as? String, let data = item["data"] else { return }
            acc[name] = data
        }

        ko_applyTopLevelFields(map: map)

        guard let extensionData = map["app_ext_data"] as? [String: Any] else { return }
        ko_applyExtensionData(extensionData: extensionData)
    }

    /// 将顶层配置字段写入全局 App 状态
    private func ko_applyTopLevelFields(map: [String: Any]) {
        KoApp.default.ko_rc_area_code = (map["rc_area_code"] as? String) ?? ""
        KoApp.default.ko_configFbId = (map["app_fb_id"] as? String) ?? ""
        KoApp.default.ko_configFbToken = (map["app_fb_client_token"] as? String) ?? ""
        KoApp.default.ko_attribution_sdk = (map["attribution_sdk"] as? String) ?? ""
        KoApp.default.ko_googleKey = (map["google_translation_key"] as? String) ?? ""
    }

    /// 解析扩展数据并写入包名动态前缀字段及邀请标志
    private func ko_applyExtensionData(extensionData: [String: Any]) {
        if let url = extensionData["webIndexUrl"] as? String {
            KoApp.default.ko_webIndexUrl = url
        }

        let dynamicPrefix = KoApp.default.ko_pkg + ":"
        let dispatchers: [String: (String) -> Void] = [
            "app_id":             { KoApp.default.ko_appId = $0 },
            "af_key":             { KoApp.default.ko_afKey = $0 },
            "aj_token":           { KoApp.default.ko_ajToken = $0 },
            "aj_purchase_token":  { KoApp.default.ko_ajPurchaseToken = $0 },
            "aj_login_token":     { KoApp.default.ko_ajLoginToken = $0 },
            "aj_register_token":  { KoApp.default.ko_ajRegisterToken = $0 },
            "aj_order_token":     { KoApp.default.ko_ajCreateOrderToken = $0 },
            "privacy":            { KoApp.default.ko_privacy = $0 },
            "terms":              { KoApp.default.ko_terms = $0 },
        ]

        for (key, value) in extensionData {
            guard key.hasPrefix(dynamicPrefix),
                  let data = value as? String,
                  !data.isEmpty else { continue }
            let suffix = String(key.dropFirst(dynamicPrefix.count))
            dispatchers[suffix]?(data)
        }

        ko_applyInviteFlagsIfNeeded(extensionData: extensionData)
    }

    private func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        let (primaryKey, fallbackKey) = ko_inviteConfigKeysForCurrentVersion()
        let resolved = (extensionData[primaryKey] as? String)
            ?? (fallbackKey.flatMap { extensionData[$0] as? String })
        guard resolved == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    private func ko_inviteConfigKeysForCurrentVersion() -> (primary: String, fallback: String?) {
        let appVersion = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        let raw = appVersion.components(separatedBy: ".")
        let components = (0..<3).map { $0 < raw.count ? raw[$0] : "0" }
        let prefix = "showInvite_"
        let primary = prefix + components.prefix(3).joined(separator: "_")
        let fallback: String? = components[2] == "0" ? (prefix + components.prefix(2).joined(separator: "_")) : nil
        return (primary, fallback)
    }
}
