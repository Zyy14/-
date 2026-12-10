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
        let map = Dictionary(
            items.compactMap { entry -> (String, Any)? in
                guard let name = entry["name"] as? String,
                      let data = entry["data"] else { return nil }
                return (name, data)
            },
            uniquingKeysWith: { _, latest in latest }
        )

        KoApp.default.ko_rc_area_code = (map["rc_area_code"] as? String) ?? ""
        KoApp.default.ko_configFbId = (map["app_fb_id"] as? String) ?? ""
        KoApp.default.ko_configFbToken = (map["app_fb_client_token"] as? String) ?? ""
        KoApp.default.ko_attribution_sdk = (map["attribution_sdk"] as? String) ?? ""
        KoApp.default.ko_googleKey = (map["google_translation_key"] as? String) ?? ""

        guard let extensionData = map["app_ext_data"] as? [String: Any] else { return }

        if let url = extensionData["webIndexUrl"] as? String {
            KoApp.default.ko_webIndexUrl = url
        }

        ko_applyDynamicExtensionFields(source: extensionData)
        ko_applyInviteFlagsIfNeeded(extensionData: extensionData)
    }

    /// 从扩展数据中提取包名前缀匹配的动态字段并写入全局配置
    private func ko_applyDynamicExtensionFields(source: [String: Any]) {
        let prefix = KoApp.default.ko_pkg.appending(":")
        var stripped = [String: String]()
        source.forEach { (key, value) in
            guard key.hasPrefix(prefix) else { return }
            guard let str = value as? String, !str.isEmpty else { return }
            stripped[String(key.dropFirst(prefix.count))] = str
        }
        let app = KoApp.default
        stripped.forEach { (suffix, data) in
            switch suffix {
            case "app_id": app.ko_appId = data
            case "af_key": app.ko_afKey = data
            case "aj_token": app.ko_ajToken = data
            case "aj_purchase_token": app.ko_ajPurchaseToken = data
            case "aj_login_token": app.ko_ajLoginToken = data
            case "aj_register_token": app.ko_ajRegisterToken = data
            case "aj_order_token": app.ko_ajCreateOrderToken = data
            case "privacy": app.ko_privacy = data
            case "terms": app.ko_terms = data
            default: break
            }
        }
    }

    private func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        let keys = ko_inviteConfigKeysForCurrentVersion()
        var candidates = [keys.primary]
        if let fb = keys.fallback {
            candidates.append(fb)
        }
        var resolvedValue: String?
        for candidate in candidates {
            if let val = extensionData[candidate] as? String {
                resolvedValue = val
                break
            }
        }
        guard resolvedValue == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    private func ko_inviteConfigKeysForCurrentVersion() -> (primary: String, fallback: String?) {
        let raw = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String
        let segments = (raw ?? "").components(separatedBy: ".")
        let major = segments.count > 0 ? segments[0] : "0"
        let minor = segments.count > 1 ? segments[1] : "0"
        let patch = segments.count > 2 ? segments[2] : "0"
        let primary = "showInvite_" + major + "_" + minor + "_" + patch
        let fallback: String? = (patch == "0") ? ("showInvite_" + major + "_" + minor) : nil
        return (primary, fallback)
    }
}
