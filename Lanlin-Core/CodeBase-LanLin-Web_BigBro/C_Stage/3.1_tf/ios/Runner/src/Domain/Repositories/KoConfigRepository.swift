//
//  KoConfigRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 配置项处理上下文
fileprivate class KoConfigItemContext {
    var ko_itemMap: [String: Any] = [:]
    var ko_extData: [String: Any]?
    
    func ko_buildFromItems(items: [[String: Any]]) {
        items.forEach { element in
            guard let nameValue = element["name"] as? String else { return }
            guard let dataValue = element["data"] else { return }
            ko_itemMap[nameValue] = dataValue
        }
        ko_extData = ko_itemMap["app_ext_data"] as? [String: Any]
    }
}

/// 邀请配置解析器
fileprivate class KoInviteConfigParser {
    private var ko_versionSegments: [String] = []
    private var ko_extData: [String: Any] = [:]
    
    func ko_configure(segments: [String], extData: [String: Any]) {
        ko_versionSegments = segments
        ko_extData = extData
    }
    
    func ko_resolveInviteStatus() -> Bool {
        let keyBuilder: ([String]) -> String = { parts in
            var result = "showInvite_"
            result = result + parts.joined(separator: "_")
            return result
        }
        
        let primaryKey = keyBuilder(Array(ko_versionSegments.prefix(3)))
        let primaryValue = ko_extData[primaryKey] as? String
        
        var resolvedValue = primaryValue
        
        let thirdSegment = ko_versionSegments.count >= 3 ? ko_versionSegments[2] : "0"
        let shouldCheckFallback = (primaryValue == nil) && (thirdSegment == "0")
        
        if shouldCheckFallback {
            let fallbackKey = keyBuilder(Array(ko_versionSegments.prefix(2)))
            resolvedValue = ko_extData[fallbackKey] as? String
        }
        
        return resolvedValue == "1"
    }
}

/// 配置数据仓储
public class KoConfigRepository: NSObject {
    
    // MARK: - Properties
    private var ko_config: [String: Any]?
    private var ko_encConfig: [String: String]?
    private var ko_strategy: [String: Any]?
    private lazy var ko_inviteParser: KoInviteConfigParser = KoInviteConfigParser()
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Config Management
    
    /// 保存配置
    public func ko_saveConfig(config: [String: Any]) {
        let configData = config
        ko_config = configData
        ko_applyConfigToApp(data: configData)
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
        ko_syncStrategyToGlobal(strategyData: strategy)
    }
    
    /// 获取策略
    public func ko_getStrategy() -> [String: Any]? {
        return ko_strategy
    }
    
    /// 获取策略对象
    public func ko_getStrategyObject() -> KoAppStrategy {
        let currentStrategy = ko_strategy
        return ko_buildStrategyObject(fromData: currentStrategy)
    }
    
    // MARK: - Config Items
    
    /// 从配置中提取并保存各项数据
    public func ko_parseConfigItems(config: [String: Any]) {
        guard let itemsArray = config["items"] as? [[String: Any]] else { return }
        
        let context = KoConfigItemContext()
        context.ko_buildFromItems(items: itemsArray)
        
        ko_distributeConfigValues(context: context)
        
        guard let extData = context.ko_extData else { return }
        ko_processExtensionData(extData: extData)
    }
    
    // MARK: - Private Methods
    
    /// 解析邀请码配置
    private func ko_parseInviteConfig(extensionData: [String: Any]) {
        let versionSegments = ko_extractNormalizedVersionSegments()
        ko_inviteParser.ko_configure(segments: versionSegments, extData: extensionData)
        
        let shouldActivate = ko_inviteParser.ko_resolveInviteStatus()
        ko_applyInviteFlags(activated: shouldActivate)
    }
    
    /// 同步配置到App
    private func ko_applyConfigToApp(data: [String: Any]) {
        KoApp.default.ko_config = data
    }
    
    /// 同步策略到全局
    private func ko_syncStrategyToGlobal(strategyData: [String: Any]) {
        KoApp.default.ko_strategy = strategyData
    }
    
    /// 构建策略对象
    private func ko_buildStrategyObject(fromData data: [String: Any]?) -> KoAppStrategy {
        return KoAppStrategy(strategyData: data)
    }
    
    /// 分发配置项值到App
    private func ko_distributeConfigValues(context: KoConfigItemContext) {
        let appInstance = KoApp.default
        let itemMap = context.ko_itemMap
        
        let stringExtractor: (String) -> String = { key in
            return (itemMap[key] as? String) ?? ""
        }
        
        appInstance.ko_rc_area_code = stringExtractor("rc_area_code")
        appInstance.ko_configFbId = stringExtractor("app_fb_id")
        appInstance.ko_configFbToken = stringExtractor("app_fb_client_token")
        appInstance.ko_attribution_sdk = stringExtractor("attribution_sdk")
        appInstance.ko_googleKey = stringExtractor("google_translation_key")
    }
    
    /// 处理扩展数据
    private func ko_processExtensionData(extData: [String: Any]) {
        if let webUrl = extData["webIndexUrl"] as? String {
            KoApp.default.ko_webIndexUrl = webUrl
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
        
        ko_parseInviteConfig(extensionData: extData)
    }
    
    /// 提取标准化版本号段
    private func ko_extractNormalizedVersionSegments() -> [String] {
        let bundleInfo = Bundle.main.infoDictionary
        let rawVersion = (bundleInfo?["CFBundleShortVersionString"] as? String) ?? ""
        var segments = rawVersion.components(separatedBy: ".")
        
        let padSegments: () -> Void = {
            while segments.count < 3 {
                segments.append("0")
            }
        }
        padSegments()
        
        return segments
    }
    
    /// 应用邀请标志
    private func ko_applyInviteFlags(activated: Bool) {
        guard activated else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }
}
