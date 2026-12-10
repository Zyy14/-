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
    
    public init(code: Int, msg: String, data: Any?) {
        self.ko_code = code
        self.ko_msg = msg
        self.ko_data = data
    }
    
    // MARK: - Public Methods
    
    /// 转换为JSON字典
    public func ko_toJson() -> [String: Any] {
        return ko_buildResponseFields()
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        let ko_successTable: [(Int, Bool)] = [(0, true)]
        return ko_successTable.first(where: { $0.0 == ko_code })?.1 ?? false
    }
}

private extension KoNetworkResponse {
    
    /// 构建响应字段键值对序列并聚合为字典
    func ko_buildResponseFields() -> [String: Any] {
        let ko_pairs: [(String, Any)] = [
            ko_fieldPair(key: "code", value: ko_code),
            ko_fieldPair(key: "msg", value: ko_msg),
            ko_fieldPair(key: "data", value: ko_resolvedData())
        ]
        return ko_pairs.reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
    }
    
    /// 将单个键值封装为元组
    func ko_fieldPair(key: String, value: Any) -> (String, Any) {
        return (key, value)
    }
    
    /// 解析 data 字段，nil 时回退为空字典
    func ko_resolvedData() -> Any {
        guard let d = ko_data else { return [:] as [String: Any] }
        return d
    }
}
