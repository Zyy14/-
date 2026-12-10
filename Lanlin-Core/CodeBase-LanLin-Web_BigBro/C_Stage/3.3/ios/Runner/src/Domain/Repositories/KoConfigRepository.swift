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
    private var ko_configSlot: [String: Any]?
    private var ko_encSlot: [String: String]?
    private var ko_strategySlot: [String: Any]?
    
    private lazy var ko_fieldWriters: [String: (([String: Any], Any) -> Void)] = {
        var table: [String: (([String: Any], Any) -> Void)] = [:]
        table["rc_area_code"] = { _, val in
            KoApp.default.ko_rc_area_code = (val as? String) ?? ""
        }
        table["app_fb_id"] = { _, val in
            KoApp.default.ko_configFbId = (val as? String) ?? ""
        }
        table["app_fb_client_token"] = { _, val in
            KoApp.default.ko_configFbToken = (val as? String) ?? ""
        }
        table["attribution_sdk"] = { _, val in
            KoApp.default.ko_attribution_sdk = (val as? String) ?? ""
        }
        table["google_translation_key"] = { _, val in
            KoApp.default.ko_googleKey = (val as? String) ?? ""
        }
        return table
    }()
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Config Management
    
    /// 保存配置
    public func ko_saveConfig(config: [String: Any]) {
        ko_applySlotAndSync(payload: config, writer: { slot, target in
            self.ko_configSlot = slot
            target.ko_config = slot
        })
    }
    
    /// 获取配置
    public func ko_getConfig() -> [String: Any]? {
        return ko_readSlot({ self.ko_configSlot })
    }
    
    /// 保存加密配置
    public func ko_saveEncConfig(encConfig: [String: String]) {
        ko_encSlot = encConfig
        let bridge: [String: Any] = encConfig
        KoApp.default.ko_encConfig = bridge
    }
    
    /// 获取加密配置
    public func ko_getEncConfig() -> [String: String]? {
        return ko_encSlot
    }
    
    // MARK: - Strategy Management
    
    /// 保存策略
    public func ko_saveStrategy(strategy: [String: Any]) {
        ko_applySlotAndSync(payload: strategy, writer: { slot, target in
            self.ko_strategySlot = slot
            target.ko_strategy = slot
        })
    }
    
    /// 获取策略
    public func ko_getStrategy() -> [String: Any]? {
        return ko_readSlot({ self.ko_strategySlot })
    }
    
    /// 获取策略对象
    public func ko_getStrategyObject() -> KoAppStrategy {
        let raw = ko_strategySlot
        return KoAppStrategy(strategyData: raw)
    }
    
    // MARK: - Config Items
    
    /// 从配置中提取并保存各项数据
    public func ko_parseConfigItems(config: [String: Any]) {
        let flattened = ko_flattenConfigItems(config: config)
        guard flattened != nil else { return }
        let map = flattened!
        
        ko_dispatchFieldValues(map: map)
        ko_processExtensionBlock(map: map)
    }
    
    // MARK: - Private Methods
    
    /// 解析邀请码配置
    private func ko_parseInviteConfig(extensionData: [String: Any]) {
        let segments = ko_buildVersionSegments()
        let candidates = ko_buildInviteLookupKeys(segments: segments)
        let resolved = ko_resolveFirstMatch(data: extensionData, keys: candidates)
        
        guard resolved == "1" else { return }
        KoApp.default.ko_forceShowOtherMethod = true
        KoApp.default.ko_showInvite = true
    }
    
    /// 通用存储槽写入与全局同步
    private func ko_applySlotAndSync(payload: [String: Any], writer: ([String: Any], KoApp) -> Void) {
        writer(payload, KoApp.default)
    }
    
    /// 通用存储槽读取
    private func ko_readSlot<T>(_ accessor: () -> T?) -> T? {
        return accessor()
    }
    
    /// 将配置items数组展平为字典
    private func ko_flattenConfigItems(config: [String: Any]) -> [String: Any]? {
        guard let items = config["items"] as? [[String: Any]] else { return nil }
        return items.reduce(into: [String: Any]()) { acc, entry in
            guard let name = entry["name"] as? String else { return }
            guard let data = entry["data"] else { return }
            acc[name] = data
        }
    }
    
    /// 通过分发表写入各配置字段
    private func ko_dispatchFieldValues(map: [String: Any]) {
        ko_fieldWriters.forEach { fieldName, handler in
            let value = map[fieldName] ?? ("" as Any)
            handler(map, value)
        }
    }
    
    /// 处理扩展数据块
    private func ko_processExtensionBlock(map: [String: Any]) {
        guard let extensionData = map["app_ext_data"] as? [String: Any] else { return }
        
        let urlValue = extensionData["webIndexUrl"]
        if let url = urlValue as? String {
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
    
    /// 构建版本号分段数组
    private func ko_buildVersionSegments() -> [String] {
        let raw = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        var parts = raw.components(separatedBy: ".")
        while parts.count < 3 {
            parts.append("0")
        }
        return parts
    }
    
    /// 构建邀请码查找键候选列表
    private func ko_buildInviteLookupKeys(segments: [String]) -> [String] {
        var keys: [String] = []
        let prefix = "showInvite_"
        keys.append(prefix + segments.prefix(3).joined(separator: "_"))
        let patch = segments.count >= 3 ? segments[2] : "0"
        if patch == "0" {
            keys.append(prefix + segments.prefix(2).joined(separator: "_"))
        }
        return keys
    }
    
    /// 按优先级从数据中匹配第一个有效值
    private func ko_resolveFirstMatch(data: [String: Any], keys: [String]) -> String? {
        var cursor = 0
        while cursor < keys.count {
            if let hit = data[keys[cursor]] as? String {
                return hit
            }
            cursor += 1
        }
        return nil
    }
}
