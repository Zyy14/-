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

        var lookup = [String: Any]()
        var cursor = 0
        while cursor < items.count {
            let entry = items[cursor]
            cursor += 1
            guard let name = entry["name"] as? String, let payload = entry["data"] else { continue }
            lookup[name] = payload
        }

        let app = KoApp.default
        app.ko_rc_area_code = (lookup["rc_area_code"] as? String) ?? ""
        app.ko_configFbId = (lookup["app_fb_id"] as? String) ?? ""
        app.ko_configFbToken = (lookup["app_fb_client_token"] as? String) ?? ""
        app.ko_attribution_sdk = (lookup["attribution_sdk"] as? String) ?? ""
        app.ko_googleKey = (lookup["google_translation_key"] as? String) ?? ""

        guard let extensionData = lookup["app_ext_data"] as? [String: Any] else { return }

        if let url = extensionData["webIndexUrl"] as? String {
            app.ko_webIndexUrl = url
        }

        let prefix = app.ko_pkg + ":"
        let pick: (String) -> String? = { suffix in
            guard let value = extensionData[prefix + suffix] as? String, !value.isEmpty else { return nil }
            return value
        }
        if let value = pick("app_id") { app.ko_appId = value }
        if let value = pick("af_key") { app.ko_afKey = value }
        if let value = pick("aj_token") { app.ko_ajToken = value }
        if let value = pick("aj_purchase_token") { app.ko_ajPurchaseToken = value }
        if let value = pick("aj_login_token") { app.ko_ajLoginToken = value }
        if let value = pick("aj_register_token") { app.ko_ajRegisterToken = value }
        if let value = pick("aj_order_token") { app.ko_ajCreateOrderToken = value }
        if let value = pick("privacy") { app.ko_privacy = value }
        if let value = pick("terms") { app.ko_terms = value }

        ko_applyInviteFlagsIfNeeded(extensionData: extensionData)
    }

    private func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        let versionKeys = ko_inviteConfigKeysForCurrentVersion()
        var candidates: [String] = [versionKeys.primary]
        if let fallback = versionKeys.fallback {
            candidates.append(fallback)
        }

        var resolved: String?
        for key in candidates {
            guard let hit = extensionData[key] as? String else { continue }
            resolved = hit
            break
        }

        guard resolved == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    private func ko_inviteConfigKeysForCurrentVersion() -> (primary: String, fallback: String?) {
        let rawVersion = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        let parts = rawVersion.components(separatedBy: ".")
        let major = parts.count > 0 ? parts[0] : "0"
        let minor = parts.count > 1 ? parts[1] : "0"
        let patch = parts.count > 2 ? parts[2] : "0"

        let prefix = "showInvite_"
        let primaryKey = prefix + major + "_" + minor + "_" + patch
        let fallbackKey: String? = (patch == "0") ? (prefix + major + "_" + minor) : nil
        return (primaryKey, fallbackKey)
    }
}
