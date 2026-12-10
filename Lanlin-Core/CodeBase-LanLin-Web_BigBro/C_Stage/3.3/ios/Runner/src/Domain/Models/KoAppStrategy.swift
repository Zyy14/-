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
        self.ko_isReviewPkg = false
        super.init()
        ko_resolveReviewFlag(from: strategyData)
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
    
    // MARK: - Private Methods
    
    /// 从策略数据中解析审核包标记
    private func ko_resolveReviewFlag(from payload: [String: Any]?) {
        guard let data = payload else { return }
        guard let flag = data["isReviewPkg"] else { return }
        if let boolVal = flag as? Bool {
            ko_isReviewPkg = boolVal
        }
    }
}
