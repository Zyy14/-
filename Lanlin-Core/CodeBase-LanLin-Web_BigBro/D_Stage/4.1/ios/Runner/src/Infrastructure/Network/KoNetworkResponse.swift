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

    private let ko_successCodes: Set<Int> = [0]
    
    public init(code: Int, msg: String, data: Any?) {
        self.ko_code = code
        self.ko_msg = msg
        self.ko_data = data
    }
    
    // MARK: - Public Methods
    
    /// 转换为JSON字典
    public func ko_toJson() -> [String: Any] {
        /* 原实现保留：
        return [
            "code": ko_code,
            "msg": ko_msg,
            "data": ko_data ?? [:]
        ]
        */
        let fields: [(String, Any)] = [
            ("code", ko_code),
            ("msg", ko_msg),
            ("data", ko_data ?? [:])
        ]
        return fields.reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        /* 原实现保留：
        return ko_code == 0
        */
        return ko_successCodes.contains(ko_code)
    }
}
