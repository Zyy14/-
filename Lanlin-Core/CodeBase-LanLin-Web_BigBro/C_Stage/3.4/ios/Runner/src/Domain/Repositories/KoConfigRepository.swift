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
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                ko_config = config
                phase = 1
                continue
            }
            if phase == 1 {
                KoApp.default.ko_config = config
                phase = 2
            }
        }
    }
    
    /// 获取配置
    public func ko_getConfig() -> [String: Any]? {
        var step = 0
        var value: [String: Any]?
        while step < 2 {
            if step == 0 {
                value = ko_config
                step = 1
                continue
            }
            if step == 1 {
                return value
            }
        }
        return nil
    }
    
    /// 保存加密配置
    public func ko_saveEncConfig(encConfig: [String: String]) {
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                ko_encConfig = encConfig
                phase = 1
                continue
            }
            if phase == 1 {
                KoApp.default.ko_encConfig = encConfig
                phase = 2
            }
        }
    }
    
    /// 获取加密配置
    public func ko_getEncConfig() -> [String: String]? {
        var step = 0
        var value: [String: String]?
        while step < 2 {
            if step == 0 {
                value = ko_encConfig
                step = 1
                continue
            }
            if step == 1 {
                return value
            }
        }
        return nil
    }
    
    // MARK: - Strategy Management
    
    /// 保存策略
    public func ko_saveStrategy(strategy: [String: Any]) {
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                ko_strategy = strategy
                phase = 1
                continue
            }
            if phase == 1 {
                KoApp.default.ko_strategy = strategy
                phase = 2
            }
        }
    }
    
    /// 获取策略
    public func ko_getStrategy() -> [String: Any]? {
        var step = 0
        var value: [String: Any]?
        while step < 2 {
            if step == 0 {
                value = ko_strategy
                step = 1
                continue
            }
            if step == 1 {
                return value
            }
        }
        return nil
    }
    
    /// 获取策略对象
    public func ko_getStrategyObject() -> KoAppStrategy {
        var strategyData: [String: Any]?
        var isReview = false
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                strategyData = ko_strategy
                let flag = strategyData?["isReviewPkg"] as? Bool ?? false
                isReview = flag
                phase = 1
                continue
            }
            if phase == 1 {
                let s = KoAppStrategy()
                s.ko_strategyData = strategyData
                s.ko_isReviewPkg = isReview
                return s
            }
        }
        let s = KoAppStrategy()
        s.ko_strategyData = ko_strategy
        s.ko_isReviewPkg = ko_strategy?["isReviewPkg"] as? Bool ?? false
        return s
    }
    
    // MARK: - Config Items
    
    /// 从配置中提取并保存各项数据
    public func ko_parseConfigItems(config: [String: Any]) {
        guard let items = config["items"] as? [[String: Any]] else { return }
        
        var map = [String: Any]()
        var index = 0
        let count = items.count
        while index < count {
            let item = items[index]
            if let name = item["name"] as? String, let data = item["data"] {
                map[name] = data
            }
            index += 1
        }
        
        let keys = ["rc_area_code", "app_fb_id", "app_fb_client_token", "attribution_sdk", "google_translation_key"]
        var step = 0
        while step < keys.count {
            let key = keys[step]
            let value = map[key] as? String ?? ""
            if key == "rc_area_code" {
                KoApp.default.ko_rc_area_code = value
            } else if key == "app_fb_id" {
                KoApp.default.ko_configFbId = value
            } else if key == "app_fb_client_token" {
                KoApp.default.ko_configFbToken = value
            } else if key == "attribution_sdk" {
                KoApp.default.ko_attribution_sdk = value
            } else if key == "google_translation_key" {
                KoApp.default.ko_googleKey = value
            }
            step += 1
        }
        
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
    
    // MARK: - Private Methods
    
    /// 解析邀请码配置
    private func ko_parseInviteConfig(extensionData: [String: Any]) {
        let bundleInfo = Bundle.main.infoDictionary
        let appVersion = (bundleInfo?["CFBundleShortVersionString"] as? String ?? "")
        var versionComponents = appVersion.components<String>(separatedBy: ".")
        while versionComponents.count < 3 {
            versionComponents.append("0")
        }
        
        let inviteKeyPrefix = "showInvite_"
        var inviteKey3 = ""
        var inviteKey2: String?
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                inviteKey3 = inviteKeyPrefix + versionComponents.prefix(3).joined(separator: "_")
                let thirdComponent = versionComponents.count >= 3 ? versionComponents[2] : "0"
                inviteKey2 = (thirdComponent == "0") ? (inviteKeyPrefix + versionComponents.prefix(2).joined(separator: "_")) : nil
                phase = 1
                continue
            }
            if phase == 1 {
                var inviteValue = extensionData[inviteKey3] as? String
                if inviteValue == nil, let key2 = inviteKey2 {
                    inviteValue = extensionData[key2] as? String
                }
                
                let shouldForceInvite = (inviteValue == "1")
                if shouldForceInvite {
                    KoApp.default.ko_forceShowOtherMethod = true
                    KoApp.default.ko_showInvite = true
                }
                phase = 2
            }
        }
    }
}
