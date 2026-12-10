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
    private var ko_configItemHandlers: [String: (Any) -> Void]?
    
    // MARK: - Initialization
    public override init() {
        super.init()
        ko_setupConfigHandlers()
    }
    
    // MARK: - Config Management
    
    /// 保存配置
    public func ko_saveConfig(config: [String: Any]) {
        /* 原实现保留：
        ko_config = config
        KoApp.default.ko_config = config
        */
        let configData = config
        let saveAction = {
            self.ko_config = configData
            KoApp.default.ko_config = configData
        }
        saveAction()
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
        /* 原实现保留：
        return KoAppStrategy(strategyData: ko_strategy)
        */
        let strategyData = ko_strategy
        let strategyBuilder: ([String: Any]?) -> KoAppStrategy = { data in
            return KoAppStrategy(strategyData: data)
        }
        return strategyBuilder(strategyData)
    }
    
    // MARK: - Config Items
    
    /// 从配置中提取并保存各项数据
    public func ko_parseConfigItems(config: [String: Any]) {
        /* 原实现保留：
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
        
        if let extensionData = map["app_ext_data"] as? [String: Any] {
            if let url = extensionData["webIndexUrl"] as? String {
                KoApp.default.ko_webIndexUrl = url
            }
            
            ko_parseInviteConfig(extensionData: extensionData)
        }
        */
        
        guard let itemsArray = config["items"] as? [[String: Any]] else { return }
        
        let dataMap = ko_transformItemsToMap(items: itemsArray)
        ko_distributeConfigValues(dataMap: dataMap)
    }
    
    // MARK: - Private Methods
    
    /// 配置转换管道处理
    private func ko_transformItemsToMap(items: [[String: Any]]) -> [String: Any] {
        return items.reduce(into: [String: Any]()) { result, item in
            guard let name = item["name"] as? String else { return }
            guard let data = item["data"] else { return }
            result[name] = data
        }
    }
    
    /// 分发配置值到目标位置
    private func ko_distributeConfigValues(dataMap: [String: Any]) {
        let configKeys = ["rc_area_code", "app_fb_id", "app_fb_client_token", "attribution_sdk", "google_translation_key"]
        
        configKeys.forEach { key in
            guard let handler = ko_configItemHandlers?[key] else { return }
            let value = dataMap[key]
            handler(value)
        }
        
        if let extData = dataMap["app_ext_data"] as? [String: Any] {
            ko_processExtensionData(extensionData: extData)
        }
    }
    
    /// 设置配置项处理器映射表
    private func ko_setupConfigHandlers() {
        ko_configItemHandlers = [
            "rc_area_code": { value in
                KoApp.default.ko_rc_area_code = (value as? String) ?? ""
            },
            "app_fb_id": { value in
                KoApp.default.ko_configFbId = (value as? String) ?? ""
            },
            "app_fb_client_token": { value in
                KoApp.default.ko_configFbToken = (value as? String) ?? ""
            },
            "attribution_sdk": { value in
                KoApp.default.ko_attribution_sdk = (value as? String) ?? ""
            },
            "google_translation_key": { value in
                KoApp.default.ko_googleKey = (value as? String) ?? ""
            }
        ]
    }
    
    /// 处理扩展数据配置
    private func ko_processExtensionData(extensionData: [String: Any]) {
        let urlProcessor: ([String: Any]) -> Void = { data in
            if let webUrl = data["webIndexUrl"] as? String {
                KoApp.default.ko_webIndexUrl = webUrl
            }
        }
        urlProcessor(extensionData)
        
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
    
    /// 解析邀请码配置
    private func ko_parseInviteConfig(extensionData: [String: Any]) {
        /* 原实现保留：
        let bundleInfo = Bundle.main.infoDictionary
        let appVersion = (bundleInfo?["CFBundleShortVersionString"] as? String ?? "")
        var versionComponents = appVersion.components(separatedBy: ".")
        while versionComponents.count < 3 {
            versionComponents.append("0")
        }
        
        let inviteKeyPrefix = "showInvite_"
        let inviteKey3 = inviteKeyPrefix + versionComponents.prefix(3).joined(separator: "_")
        let thirdComponent = versionComponents.count >= 3 ? versionComponents[2] : "0"
        let inviteKey2: String? = (thirdComponent == "0") ? (inviteKeyPrefix + versionComponents.prefix(2).joined(separator: "_")) : nil
        
        var inviteValue = extensionData[inviteKey3] as? String
        if inviteValue == nil, let key2 = inviteKey2 {
            inviteValue = extensionData[key2] as? String
        }
        
        let shouldForceInvite = (inviteValue == "1")
        if shouldForceInvite {
            KoApp.default.ko_forceShowOtherMethod = true
            KoApp.default.ko_showInvite = true
        }
        */
        
        let versionInfo = ko_extractVersionComponents()
        let lookupKeys = ko_generateInviteKeys(versionComponents: versionInfo)
        
        guard let foundValue = ko_searchInviteValue(keys: lookupKeys, data: extensionData) else { return }
        ko_applyInviteSettings(configValue: foundValue)
    }
    
    /// 提取版本组件信息
    private func ko_extractVersionComponents() -> [String] {
        let bundleDict = Bundle.main.infoDictionary
        let versionString = (bundleDict?["CFBundleShortVersionString"] as? String) ?? ""
        
        var components = versionString.components(separatedBy: ".")
        let requiredCount = 3
        let paddingNeeded = requiredCount - components.count
        
        if paddingNeeded > 0 {
            components.append(contentsOf: Array(repeating: "0", count: paddingNeeded))
        }
        
        return components
    }
    
    /// 生成邀请配置查找键序列
    private func ko_generateInviteKeys(versionComponents: [String]) -> [String] {
        let prefix = "showInvite_"
        var keySequence = [String]()
        
        let fullKey = prefix + versionComponents.prefix(3).joined(separator: "_")
        keySequence.append(fullKey)
        
        let patchVersion = versionComponents.count >= 3 ? versionComponents[2] : "0"
        let isZeroPatch = (patchVersion == "0")
        
        if isZeroPatch {
            let shortKey = prefix + versionComponents.prefix(2).joined(separator: "_")
            keySequence.append(shortKey)
        }
        
        return keySequence
    }
    
    /// 按优先级搜索邀请配置值
    private func ko_searchInviteValue(keys: [String], data: [String: Any]) -> String? {
        for searchKey in keys {
            if let value = data[searchKey] as? String {
                return value
            }
        }
        return nil
    }
    
    /// 应用邀请功能设置
    private func ko_applyInviteSettings(configValue: String) {
        let activationFlag = "1"
        guard configValue == activationFlag else { return }
        
        let settingsApplier: () -> Void = {
            KoApp.default.ko_forceShowOtherMethod = true
            KoApp.default.ko_showInvite = true
        }
        settingsApplier()
    }
}
