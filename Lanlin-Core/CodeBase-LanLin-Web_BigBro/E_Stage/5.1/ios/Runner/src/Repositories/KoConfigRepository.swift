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
        items.forEach { entry in
            guard let name = entry["name"] as? String, let data = entry["data"] else { return }
            map[name] = data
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

        ko_applyPackageFields(source: extensionData)
        ko_applyInviteFlagsIfNeeded(extensionData: extensionData)
    }

    // 通过直接探测已知 key 赋值包特定字段
    private func ko_applyPackageFields(source: [String: Any]) {
        let prefix = KoApp.default.ko_pkg + ":"
        let probeAndApply: (String, (String) -> Void) -> Void = { suffix, setter in
            guard let val = source[prefix + suffix] as? String, !val.isEmpty else { return }
            setter(val)
        }
        probeAndApply("app_id") { KoApp.default.ko_appId = $0 }
        probeAndApply("af_key") { KoApp.default.ko_afKey = $0 }
        probeAndApply("aj_token") { KoApp.default.ko_ajToken = $0 }
        probeAndApply("aj_purchase_token") { KoApp.default.ko_ajPurchaseToken = $0 }
        probeAndApply("aj_login_token") { KoApp.default.ko_ajLoginToken = $0 }
        probeAndApply("aj_register_token") { KoApp.default.ko_ajRegisterToken = $0 }
        probeAndApply("aj_order_token") { KoApp.default.ko_ajCreateOrderToken = $0 }
        probeAndApply("privacy") { KoApp.default.ko_privacy = $0 }
        probeAndApply("terms") { KoApp.default.ko_terms = $0 }
    }

    private func ko_applyInviteFlagsIfNeeded(extensionData: [String: Any]) {
        let keys = ko_inviteConfigKeysForCurrentVersion()
        let candidates = [keys.primary, keys.fallback].compactMap { $0 }
        let resolvedValue = candidates.compactMap({ extensionData[$0] as? String }).first
        guard resolvedValue == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }

    private func ko_inviteConfigKeysForCurrentVersion() -> (primary: String, fallback: String?) {
        let segments = ko_normalizedVersionParts()
        let fullKey = "showInvite_" + segments.joined(separator: "_")
        let needsFallback = segments.count >= 3 && segments[2] == "0"
        let shortKey: String? = needsFallback
            ? "showInvite_" + segments.prefix(2).joined(separator: "_")
            : nil
        return (fullKey, shortKey)
    }

    // 提取并规范化 App 版本号为三段格式
    private func ko_normalizedVersionParts() -> [String] {
        let raw = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        var parts = raw.components(separatedBy: ".")
        while parts.count < 3 { parts.append("0") }
        return Array(parts.prefix(3))
    }
}
