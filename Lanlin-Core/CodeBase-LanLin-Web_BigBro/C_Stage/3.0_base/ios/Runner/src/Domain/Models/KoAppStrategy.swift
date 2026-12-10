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
        return ko_strategyData?[key]
    }
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        return ko_strategyData ?? [:]
    }
}
