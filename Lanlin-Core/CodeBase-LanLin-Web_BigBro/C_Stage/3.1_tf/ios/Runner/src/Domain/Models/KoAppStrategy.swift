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
        let dataHolder = strategyData
        self.ko_strategyData = dataHolder
        let reviewFlag: Bool = {
            guard let holder = dataHolder else { return false }
            guard let rawValue = holder["isReviewPkg"] else { return false }
            guard let boolValue = rawValue as? Bool else { return false }
            return boolValue
        }()
        self.ko_isReviewPkg = reviewFlag
    }
    
    // MARK: - Public Methods
    
    /// 获取策略值
    public func ko_getValue(key: String) -> Any? {
        let extractValue: (String) -> Any? = { [weak self] targetKey in
            guard let dataSource = self?.ko_strategyData else { return nil }
            let result = dataSource[targetKey]
            return result
        }
        return extractValue(key)
    }
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        return ko_buildResultDictionary()
    }
    
    /// 构建结果字典
    private func ko_buildResultDictionary() -> [String: Any] {
        var outputDict: [String: Any] = [:]
        guard let sourceData = ko_strategyData else {
            return outputDict
        }
        sourceData.forEach { pair in
            outputDict[pair.key] = pair.value
        }
        return outputDict
    }
}
