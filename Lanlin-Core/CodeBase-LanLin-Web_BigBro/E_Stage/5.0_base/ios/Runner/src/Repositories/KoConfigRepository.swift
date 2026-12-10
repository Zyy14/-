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
        var map = [String: Any]()
        for item in items {
            if let name = item["name"] as? String, let data = item["data"] {
                map[name] = data
            }
        }

        KoApp.default.ko_rc_area_code = (map["rc_area_code"] as? String) ?? ""
        KoApp.default.ko_configFbId = (map["app_fb_id"] as? String) ?? ""
        KoApp.default.ko_configFbToken = (map["app_fb_client_token"] as? String) ?? ""
        KoApp.default.ko_attribution_sdk = (map["attribution_sdk"] as? String) ?? ""
        KoApp.default.ko_googleKey = (map["google_translation_key"] as? String) ?? ""

        guard let extensionData = map["app_ext_data"] as? [String: Any] else { return }

        if let url = extensionData["webIndexUrl"] as? String {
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

    private func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        let (primaryKey, fallbackKey) = ko_inviteConfigKeysForCurrentVersion()
        var inviteValue = extensionData[primaryKey] as? String
        if inviteValue == nil, let fallback = fallbackKey {
            inviteValue = extensionData[fallback] as? String
        }
        guard inviteValue == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    private func ko_inviteConfigKeysForCurrentVersion() -> (primary: String, fallback: String?) {
        let appVersion = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        var components = appVersion.components(separatedBy: ".")
        while components.count < 3 { components.append("0") }
        let inviteKeyPrefix = "showInvite_"
        let inviteKey3 = inviteKeyPrefix + components.prefix(3).joined(separator: "_")
        let thirdComponent = components.count >= 3 ? components[2] : "0"
        let inviteKey2: String? = (thirdComponent == "0") ? (inviteKeyPrefix + components.prefix(2).joined(separator: "_")) : nil
        return (inviteKey3, inviteKey2)
    }
}
