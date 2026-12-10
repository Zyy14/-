//
//  KoAppStrategy.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 应用策略模型
public class KoAppStrategy: NSObject {
    
    // MARK: - Properties
    public var ko_strategyData: [String: Any]?
    public var ko_isReviewPkg: Bool = false
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    public init(strategyData: [String: Any]?) {
        self.ko_strategyData = strategyData
        self.ko_isReviewPkg = strategyData?["isReviewPkg"] as? Bool ?? false
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 获取策略值
    public func ko_getValue(key: String) -> Any? {
        guard let dataSource = ko_strategyData else {
            return nil
        }
        
        let keyExists = dataSource.keys.contains(key)
        if keyExists {
            let extractedValue = dataSource[key]
            return extractedValue
        }
        
        return nil
    }
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        if let existingData = ko_strategyData {
            var resultDict: [String: Any] = [:]
            for (key, value) in existingData {
                resultDict[key] = value
            }
            return resultDict
        } else {
            let emptyDict: [String: Any] = [:]
            return emptyDict
        }
    }
}
