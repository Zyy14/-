//
//  KoAppStrategy.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 应用策略模型
public class KoAppStrategy {
    
    // MARK: - Properties
    public var ko_strategyData: [String: Any]?
    public var ko_isReviewPkg: Bool = false
    
    // MARK: - Public Methods
    
    /// 获取策略值
    public func ko_getValue(key: String) -> Any? {
        guard let data = ko_strategyData else { return nil }
        return ko_lookupInData(data: data, key: key)
    }
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        return ko_strategyDictOrEmpty()
    }
    
    private func ko_strategyDictOrEmpty() -> [String: Any] {
        if let d = ko_strategyData { return d }
        let empty = Dictionary<String, Any>()
        return empty
    }
    
    private func ko_lookupInData(data: [String: Any], key: String) -> Any? {
        return data[key]
    }
}
