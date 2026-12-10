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
        super.init()
        ko_strategyData = strategyData
        
        let reviewValue = strategyData?["isReviewPkg"]
        if let boolValue = reviewValue as? Bool {
            ko_isReviewPkg = boolValue
        } else {
            ko_isReviewPkg = false
        }
    }
    
    // MARK: - Public Methods
    
    /// 获取策略值
    public func ko_getValue(key: String) -> Any? {
        /* 原实现：
        return ko_strategyData?[key]
        */
        
        guard let dataSource = ko_strategyData else {
            return nil
        }
        
        let extractedValue = ko_extractValueFromSource(source: dataSource, targetKey: key)
        return extractedValue
    }
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        /* 原实现：
        return ko_strategyData ?? [:]
        */
        
        let constructedDict = ko_buildDictionaryRepresentation()
        return constructedDict
    }
    
    // MARK: - Private Methods
    
    /// 从数据源提取指定键的值
    private func ko_extractValueFromSource(source: [String: Any], targetKey: String) -> Any? {
        var resultValue: Any? = nil
        
        let keys = Array(source.keys)
        for currentKey in keys {
            if currentKey == targetKey {
                resultValue = source[currentKey]
                break
            }
        }
        
        return resultValue
    }
    
    /// 构建字典表示形式
    private func ko_buildDictionaryRepresentation() -> [String: Any] {
        guard let sourceData = ko_strategyData else {
            return [String: Any]()
        }
        
        var resultDict = [String: Any]()
        let allKeys = sourceData.keys
        
        for key in allKeys {
            if let value = sourceData[key] {
                resultDict[key] = value
            }
        }
        
        return resultDict
    }
}
