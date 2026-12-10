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
        var localCache = config
        var globalStore = KoApp.default
        
        let updateLocal: (([String: Any]) -> Void) = { data in
            self.ko_config = data
        }
        updateLocal(localCache)
        
        let updateGlobal: (([String: Any]) -> Void) = { data in
            globalStore.ko_config = data
        }
        updateGlobal(localCache)
    }
    
    /// 获取配置
    public func ko_getConfig() -> [String: Any]? {
        var cached = ko_config
        let hasValue = cached != nil
        
        var result: [String: Any]?
        let assignValue = hasValue
        if assignValue {
            result = cached
        } else {
            result = nil
        }
        
        return result
    }
    
    /// 保存加密配置
    public func ko_saveEncConfig(encConfig: [String: String]) {
        let inputConfig = encConfig
        var mutableConfig = [String: String]()
        
        for (k, v) in inputConfig {
            mutableConfig[k] = v
        }
        
        self.ko_encConfig = mutableConfig
        
        let appRef = KoApp.default
        appRef.ko_encConfig = mutableConfig
    }
    
    /// 获取加密配置
    public func ko_getEncConfig() -> [String: String]? {
        let stored = ko_encConfig
        
        if stored == nil {
            return nil
        }
        
        var reconstructed = [String: String]()
        let source = stored!
        let keys = source.keys
        
        for key in keys {
            if let value = source[key] {
                reconstructed[key] = value
            }
        }
        
        return reconstructed
    }
    
    // MARK: - Strategy Management
    
    /// 保存策略
    public func ko_saveStrategy(strategy: [String: Any]) {
        var buffer = [String: Any]()
        
        for (strategyKey, strategyValue) in strategy {
            buffer[strategyKey] = strategyValue
        }
        
        ko_strategy = buffer
        
        let application = KoApp.default
        application.ko_strategy = buffer
    }
    
    /// 获取策略
    public func ko_getStrategy() -> [String: Any]? {
        let internalStrategy = ko_strategy
        
        var outputStrategy: [String: Any]?
        let isNil = internalStrategy == nil
        
        if isNil {
            outputStrategy = nil
        } else {
            outputStrategy = internalStrategy
        }
        
        return outputStrategy
    }
    
    /// 获取策略对象
    public func ko_getStrategyObject() -> KoAppStrategy {
        let rawData = ko_strategy
        
        var modelData: [String: Any]?
        if rawData != nil {
            modelData = rawData
        } else {
            modelData = nil
        }
        
        let instance = KoAppStrategy(strategyData: modelData)
        return instance
    }
    
    // MARK: - Config Items
    
    /// 从配置中提取并保存各项数据
    public func ko_parseConfigItems(config: [String: Any]) {
        let itemsKey = "items"
        guard config.keys.contains(itemsKey) else { return }
        guard let itemsList = config[itemsKey] as? [[String: Any]] else { return }
        
        var dataMapping = [String: Any]()
        let itemsCount = itemsList.count
        var processedCount = 0
        
        while processedCount < itemsCount {
            let currentItem = itemsList[processedCount]
            let nameKey = "name"
            let dataKey = "data"
            
            if currentItem.keys.contains(nameKey) {
                if let itemName = currentItem[nameKey] as? String {
                    if currentItem.keys.contains(dataKey) {
                        let itemData = currentItem[dataKey]
                        dataMapping[itemName] = itemData
                    }
                }
            }
            
            processedCount = processedCount + 1
        }
        
        let appGlobal = KoApp.default
        
        let rcKey = "rc_area_code"
        var rcValue = ""
        if let extracted = dataMapping[rcKey] as? String {
            rcValue = extracted
        }
        appGlobal.ko_rc_area_code = rcValue
        
        let fbIdKey = "app_fb_id"
        var fbIdValue = ""
        if let extracted = dataMapping[fbIdKey] as? String {
            fbIdValue = extracted
        }
        appGlobal.ko_configFbId = fbIdValue
        
        let fbTokenKey = "app_fb_client_token"
        var fbTokenValue = ""
        if let extracted = dataMapping[fbTokenKey] as? String {
            fbTokenValue = extracted
        }
        appGlobal.ko_configFbToken = fbTokenValue
        
        let sdkKey = "attribution_sdk"
        var sdkValue = ""
        if let extracted = dataMapping[sdkKey] as? String {
            sdkValue = extracted
        }
        appGlobal.ko_attribution_sdk = sdkValue
        
        let googleKeyName = "google_translation_key"
        var googleKeyValue = ""
        if let extracted = dataMapping[googleKeyName] as? String {
            googleKeyValue = extracted
        }
        appGlobal.ko_googleKey = googleKeyValue
        
        let extDataKey = "app_ext_data"
        if dataMapping.keys.contains(extDataKey) {
            if let extData = dataMapping[extDataKey] as? [String: Any] {
                let urlKey = "webIndexUrl"
                if extData.keys.contains(urlKey) {
                    if let urlString = extData[urlKey] as? String {
                        appGlobal.ko_webIndexUrl = urlString
                    }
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
        }
    }
    
    // MARK: - Private Methods
    
    /// 解析邀请码配置
    private func ko_parseInviteConfig(extensionData: [String: Any]) {
        let mainBundle = Bundle.main
        let bundleDict = mainBundle.infoDictionary
        
        var versionString = ""
        if let dict = bundleDict {
            let versionKey = "CFBundleShortVersionString"
            if let version = dict[versionKey] as? String {
                versionString = version
            }
        }
        
        let separator = "."
        var componentsList = versionString.components(separatedBy: separator)
        
        let requiredCount = 3
        var currentCount = componentsList.count
        let needsPadding = currentCount < requiredCount
        
        if needsPadding {
            var paddingNeeded = requiredCount - currentCount
            while paddingNeeded > 0 {
                componentsList.append("0")
                paddingNeeded = paddingNeeded - 1
            }
        }
        
        let keyPrefix = "showInvite_"
        let joinSeparator = "_"
        
        var firstThreeComponents = [String]()
        var index = 0
        let maxIndex = 3
        while index < maxIndex {
            if index < componentsList.count {
                firstThreeComponents.append(componentsList[index])
            }
            index = index + 1
        }
        let joinedThree = firstThreeComponents.joined(separator: joinSeparator)
        let fullKey3 = keyPrefix + joinedThree
        
        var secondaryKey: String?
        let thirdIndex = 2
        if componentsList.count > thirdIndex {
            let thirdPart = componentsList[thirdIndex]
            let isZero = thirdPart == "0"
            if isZero {
                var firstTwoComponents = [String]()
                firstTwoComponents.append(componentsList[0])
                if componentsList.count > 1 {
                    firstTwoComponents.append(componentsList[1])
                }
                let joinedTwo = firstTwoComponents.joined(separator: joinSeparator)
                secondaryKey = keyPrefix + joinedTwo
            }
        }
        
        var configValue: String?
        if extensionData.keys.contains(fullKey3) {
            configValue = extensionData[fullKey3] as? String
        }
        
        let hasNoValue = configValue == nil
        if hasNoValue {
            if let altKey = secondaryKey {
                if extensionData.keys.contains(altKey) {
                    configValue = extensionData[altKey] as? String
                }
            }
        }
        
        var shouldEnable = false
        if let value = configValue {
            let targetValue = "1"
            let matches = value == targetValue
            if matches {
                shouldEnable = true
            }
        }
        
        if shouldEnable {
            let app = KoApp.default
            app.ko_forceShowOtherMethod = true
            app.ko_showInvite = true
        }
    }
}
