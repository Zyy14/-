//
//  KoConfigRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 配置数据仓储
public class KoConfigRepository: NSObject {
    
    // MARK: - Properties
    private var ko_config: [String: Any]?
    private var ko_encConfig: [String: String]?
    private var ko_strategy: [String: Any]?
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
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
        return KoAppStrategy(strategyData: ko_strategy)
    }
    
    // MARK: - Config Items
    
    /// 从配置中提取并保存各项数据
    public func ko_parseConfigItems(config: [String: Any]) {
        
        
        guard config["items"] is [[String: Any]] else { return }
        
        let configMap = ko_buildConfigMap(config: config)
        
        let stringExtractor: (String) -> String = { key in
            return (configMap[key] as? String) ?? ""
        }
        
        KoApp.default.ko_rc_area_code = stringExtractor("rc_area_code")
        KoApp.default.ko_configFbId = stringExtractor("app_fb_id")
        KoApp.default.ko_configFbToken = stringExtractor("app_fb_client_token")
        KoApp.default.ko_attribution_sdk = stringExtractor("attribution_sdk")
        KoApp.default.ko_googleKey = stringExtractor("google_translation_key")
        
        guard let extensionData = configMap["app_ext_data"] as? [String: Any] else { return }
        
        (extensionData["webIndexUrl"] as? String).map { url in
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
    
    /// 构建配置映射表
    private func ko_buildConfigMap(config: [String: Any]) -> [String: Any] {
        guard let items = config["items"] as? [[String: Any]] else { 
            return [:] 
        }
        
        return items.reduce(into: [String: Any]()) { result, item in
            guard let name = item["name"] as? String else { return }
            guard let data = item["data"] else { return }
            result[name] = data
        }
    }
    
    // MARK: - Private Methods
    
    /// 解析邀请码配置
    private func ko_parseInviteConfig(extensionData: [String: Any]) {
        
        
        let inviteKeys = ko_generateInviteKeys()
        
        let foundValue = inviteKeys.lazy
            .compactMap { extensionData[$0] as? String }
            .first
        
        guard foundValue == "1" else { return }
        
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }
    
    /// 生成邀请配置键列表
    private func ko_generateInviteKeys() -> [String] {
        let bundleInfo = Bundle.main.infoDictionary
        let appVersion = (bundleInfo?["CFBundleShortVersionString"] as? String) ?? ""
        var parts = appVersion.components(separatedBy: ".")
        
        while parts.count < 3 {
            parts.append("0")
        }
        
        let prefix = "showInvite_"
        let primaryKey = prefix + parts.prefix(3).joined(separator: "_")
        
        let thirdPart = parts.count >= 3 ? parts[2] : "0"
        
        guard thirdPart == "0" else {
            return [primaryKey]
        }
        
        let fallbackKey = prefix + parts.prefix(2).joined(separator: "_")
        return [primaryKey, fallbackKey]
    }
}
