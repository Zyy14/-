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
        guard let data = ko_strategyData else {
            return nil
        }
        let matched = data.first { element in
            return element.key == key
        }
        return matched?.value
    }
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        guard let data = ko_strategyData else {
            return [:]
        }
        var result: [String: Any] = [:]
        let items = Array(data)
        for element in items {
            result[element.key] = element.value
        }
        return result
    }
}
