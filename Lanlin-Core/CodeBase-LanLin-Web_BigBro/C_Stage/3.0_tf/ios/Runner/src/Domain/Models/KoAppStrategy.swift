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
        guard let dataSource = ko_strategyData else { return nil }
        let extractedValue = dataSource[key]
        return extractedValue
    }
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        if let existingData = ko_strategyData {
            return existingData
        } else {
            let emptyResult: [String: Any] = [:]
            return emptyResult
        }
    }
}
