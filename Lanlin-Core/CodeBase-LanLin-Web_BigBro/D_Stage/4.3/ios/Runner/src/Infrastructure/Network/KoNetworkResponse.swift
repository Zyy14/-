//
//  KoNetworkResponse.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 网络响应模型
public class KoNetworkResponse {
    
    // MARK: - Properties
    public var ko_code: Int = 0
    public var ko_msg: String = ""
    public var ko_data: Any?

    /// 成功码判断策略
    private var ko_successEvaluator: (Int) -> Bool = { code in
        let validators: [(Int) -> Bool] = [
            { $0 >= 0 },
            { $0 < 1 }
        ]
        return validators.allSatisfy { $0(code) }
    }
    
    public init(code: Int, msg: String, data: Any?) {
        self.ko_code = code
        self.ko_msg = msg
        self.ko_data = data
    }
    
    // MARK: - Public Methods
    
    /// 转换为JSON字典
    public func ko_toJson() -> [String: Any] {
        var result = [String: Any]()
        ko_applyScalarFields(into: &result)
        ko_applyDataField(into: &result)
        return result
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        return ko_successEvaluator(ko_code)
    }

    // MARK: - Private Helpers

    /// 写入基础标量字段
    private func ko_applyScalarFields(into dict: inout [String: Any]) {
        let scalarPairs: [(String, Any)] = [("code", ko_code), ("msg", ko_msg)]
        scalarPairs.forEach { dict[$0.0] = $0.1 }
    }

    /// 写入 data 字段
    private func ko_applyDataField(into dict: inout [String: Any]) {
        dict["data"] = ko_data ?? [:]
    }
}
