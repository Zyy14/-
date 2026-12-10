//
//  KoConfigRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 配置数据仓储
public class KoConfigRepository {
    
    // MARK: - Properties
    private var ko_config: [String: Any]?
    private var ko_encConfig: [String: String]?
    private var ko_strategy: [String: Any]?
    
    // MARK: - Config Management
    
    /// 保存配置
    public func ko_saveConfig(config: [String: Any]) {
        ko_config = config
        KoApp.default.ko_config = config
    }
    
    /// 获取配置
    public func ko_getConfig() -> [String: Any]? {
        return ko_config
    }
    
    /// 保存加密配置
    public func ko_saveEncConfig(encConfig: [String: String]) {
        ko_encConfig = encConfig
        KoApp.default.ko_encConfig = encConfig
    }
    
    /// 获取加密配置
    public func ko_getEncConfig() -> [String: String]? {
        return ko_encConfig
    }
    
    // MARK: - Strategy Management
    
    /// 保存策略
    public func ko_saveStrategy(strategy: [String: Any]) {
        ko_strategy = strategy
        KoApp.default.ko_strategy = strategy
    }
    
    /// 获取策略
    public func ko_getStrategy() -> [String: Any]? {
        return ko_strategy
    }
    
    /// 获取策略对象
    public func ko_getStrategyObject() -> KoAppStrategy {
        let s = KoAppStrategy()
        s.ko_strategyData = ko_strategy
        s.ko_isReviewPkg = ko_isReviewPkgFromStrategy()
        return s
    }
    
    /// 从配置中提取并保存各项数据
    public func ko_parseConfigItems(config: [String: Any]) {
        guard let items = config["items"] as? [[String: Any]] else { return }
        let map = ko_itemsToMap(items: items)
        ko_applyConfigMapToApp(map: map)
    }
    
    // MARK: - Private Methods
    
    private func ko_isReviewPkgFromStrategy() -> Bool {
        return (ko_strategy?["isReviewPkg"] as? Bool) ?? false
    }
    
    private func ko_itemsToMap(items: [[String: Any]]) -> [String: Any] {
        var map = Dictionary<String, Any>()
        for item in items {
            if let name = item["name"] as? String, let data = item["data"] {
                map[name] = data
            }
        }
        return map
    }
    
    private func ko_applyConfigMapToApp(map: [String: Any]) {
        KoApp.default.ko_rc_area_code = (map["rc_area_code"] as? String) ?? ""
        KoApp.default.ko_configFbId = (map["app_fb_id"] as? String) ?? ""
        KoApp.default.ko_configFbToken = (map["app_fb_client_token"] as? String) ?? ""
        KoApp.default.ko_attribution_sdk = (map["attribution_sdk"] as? String) ?? ""
        KoApp.default.ko_googleKey = (map["google_translation_key"] as? String) ?? ""
        if let extensionData = map["app_ext_data"] as? [String: Any] {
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
            
            ko_parseInviteConfig(extensionData: extensionData)
        }
    }
    
    /// 解析邀请码配置
    private func ko_parseInviteConfig(extensionData: [String: Any]) {
        let versionComponents = ko_buildVersionComponents()
        let inviteValue = ko_resolveInviteValueFromExtension(extensionData: extensionData, components: versionComponents)
        if inviteValue == "1" {
            KoApp.default.ko_forceShowOtherMethod = true
            KoApp.default.ko_showInvite = true
        }
    }
    
    private func ko_buildVersionComponents() -> [String] {
        let bundleInfo = Bundle.main.infoDictionary
        let appVersion = (bundleInfo?["CFBundleShortVersionString"] as? String) ?? ""
        var versionComponents = appVersion.components(separatedBy: ".")
        while versionComponents.count < 3 {
            versionComponents.append("0")
        }
        return versionComponents
    }
    
    private func ko_resolveInviteValueFromExtension(extensionData: [String: Any], components: [String]) -> String? {
        let inviteKeyPrefix = "showInvite_"
        let inviteKey3 = inviteKeyPrefix + components.prefix(3).joined(separator: "_")
        let thirdComponent = components.count >= 3 ? components[2] : "0"
        var inviteKey2: String? = nil
        if thirdComponent == "0" {
            inviteKey2 = inviteKeyPrefix + components.prefix(2).joined(separator: "_")
        }
        var inviteValue = extensionData[inviteKey3] as? String
        if inviteValue == nil, let key2 = inviteKey2 {
            inviteValue = extensionData[key2] as? String
        }
        return inviteValue
    }
}
