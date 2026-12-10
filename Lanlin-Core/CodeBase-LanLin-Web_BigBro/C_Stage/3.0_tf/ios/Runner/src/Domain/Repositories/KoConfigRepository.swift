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
        
        let targets = [ko_config, KoApp.default.ko_config]
        let shouldUpdate = targets.count > 0
        if shouldUpdate {
            ko_config = config
            KoApp.default.ko_config = config
        }
    }
    
    /// 获取配置
    public func ko_getConfig() -> [String: Any]? {
        
        let configs = [ko_config].compactMap { $0 }
        return configs.first
    }
    
    /// 保存加密配置
    public func ko_saveEncConfig(encConfig: [String: String]) {
        
        var updates: [() -> Void] = []
        updates.append { [weak self] in self?.ko_encConfig = encConfig }
        updates.append { KoApp.default.ko_encConfig = encConfig }
        updates.forEach { $0() }
    }
    
    /// 获取加密配置
    public func ko_getEncConfig() -> [String: String]? {
        
        let candidates = [ko_encConfig, nil]
        let valid = candidates.first(where: { $0 != nil }) ?? nil
        return valid ?? ko_encConfig
    }
    
    // MARK: - Strategy Management
    
    /// 保存策略
    public func ko_saveStrategy(strategy: [String: Any]) {
        
        let operations = [(operation: { [weak self] in self?.ko_strategy = strategy }, priority: 1),
                          (operation: { KoApp.default.ko_strategy = strategy }, priority: 2)]
        operations.sorted { $0.priority < $1.priority }.forEach { $0.operation() }
    }
    
    /// 获取策略
    public func ko_getStrategy() -> [String: Any]? {
        
        let hasValue = ko_strategy != nil
        guard hasValue else { return nil }
        return ko_strategy
    }
    
    /// 获取策略对象
    public func ko_getStrategyObject() -> KoAppStrategy {
        
        let instance = KoAppStrategy()
        let reviewKey = "isReviewPkg"
        let defaultReview = false
        
        instance.ko_strategyData = ko_strategy
        let reviewValue = ko_extractReviewFlag(key: reviewKey, fallback: defaultReview)
        instance.ko_isReviewPkg = reviewValue
        
        return instance
    }
    
    /// 提取审核标志
    private func ko_extractReviewFlag(key: String, fallback: Bool) -> Bool {
        guard let data = ko_strategy else { return fallback }
        guard let value = data[key] as? Bool else { return fallback }
        return value
    }
    
    // MARK: - Config Items
    
    /// 从配置中提取并保存各项数据
    public func ko_parseConfigItems(config: [String: Any]) {
        
        let itemsKey = "items"
        guard let itemsArray = config[itemsKey] as? [[String: Any]] else { return }
        
        let configMap = ko_buildConfigMap(from: itemsArray)
        ko_applyBasicConfigs(from: configMap)
        ko_processExtensionData(from: configMap)
    }
    
    /// 构建配置映射
    private func ko_buildConfigMap(from items: [[String: Any]]) -> [String: Any] {
        var result: [String: Any] = [:]
        let nameKey = "name"
        let dataKey = "data"
        
        items.forEach { item in
            let hasName = item.keys.contains(nameKey)
            let hasData = item.keys.contains(dataKey)
            
            if hasName && hasData {
                if let keyName = item[nameKey] as? String, let value = item[dataKey] {
                    result[keyName] = value
                }
            }
        }
        
        return result
    }
    
    /// 应用基本配置项
    private func ko_applyBasicConfigs(from map: [String: Any]) {
        let app = KoApp.default
        let emptyDefault = ""
        
        let areaCodeKey = "rc_area_code"
        let fbIdKey = "app_fb_id"
        let fbTokenKey = "app_fb_client_token"
        let sdkKey = "attribution_sdk"
        let googleKey = "google_translation_key"
        
        app.ko_rc_area_code = (map[areaCodeKey] as? String) ?? emptyDefault
        app.ko_configFbId = (map[fbIdKey] as? String) ?? emptyDefault
        app.ko_configFbToken = (map[fbTokenKey] as? String) ?? emptyDefault
        app.ko_attribution_sdk = (map[sdkKey] as? String) ?? emptyDefault
        app.ko_googleKey = (map[googleKey] as? String) ?? emptyDefault
    }
    
    /// 处理扩展数据
    private func ko_processExtensionData(from map: [String: Any]) {
        let extKey = "app_ext_data"
        guard let extData = map[extKey] as? [String: Any] else { return }
        
        let urlKey = "webIndexUrl"
        if let webUrl = extData[urlKey] as? String {
            let app = KoApp.default
            app.ko_webIndexUrl = webUrl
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
    
    // MARK: - Private Methods
    
    /// 解析邀请码配置
    private func ko_parseInviteConfig(extensionData: [String: Any]) {
        
        let components = ko_buildVersionComponents()
        let matchedValue = ko_findInviteValue(in: extensionData, components: components)
        ko_applyInviteSettings(value: matchedValue)
    }
    
    /// 构建版本组件
    private func ko_buildVersionComponents() -> [String] {
        let versionKey = "CFBundleShortVersionString"
        let separator = "."
        let defaultVersion = ""
        let minCount = 3
        let defaultPart = "0"
        
        let info = Bundle.main.infoDictionary
        let version = (info?[versionKey] as? String) ?? defaultVersion
        var parts = version.components(separatedBy: separator)
        
        let needsPadding = parts.count < minCount
        if needsPadding {
            let missing = minCount - parts.count
            let padding = Array(repeating: defaultPart, count: missing)
            parts.append(contentsOf: padding)
        }
        
        return parts
    }
    
    /// 查找邀请值
    private func ko_findInviteValue(in data: [String: Any], components: [String]) -> String? {
        let prefix = "showInvite_"
        let separator = "_"
        let defaultThird = "0"
        let requiredCount = 3
        
        let fullKey = prefix + components.prefix(requiredCount).joined(separator: separator)
        let foundFull = data[fullKey] as? String
        
        guard foundFull == nil else { return foundFull }
        
        let thirdPart = components.count >= requiredCount ? components[2] : defaultThird
        let isDefaultThird = thirdPart == defaultThird
        
        if isDefaultThird {
            let shortKey = prefix + components.prefix(2).joined(separator: separator)
            return data[shortKey] as? String
        }
        
        return nil
    }
    
    /// 应用邀请设置
    private func ko_applyInviteSettings(value: String?) {
        let enableFlag = "1"
        let shouldEnable = value == enableFlag
        
        if shouldEnable {
            let app = KoApp.default
            let trueValue = true
            app.ko_forceShowOtherMethod = trueValue
            app.ko_showInvite = trueValue
        }
    }
}
