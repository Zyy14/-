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
    
    // MARK: - Public Methods
    
    /// 转换为JSON字典
    public func ko_toJson() -> [String: Any] {
        var out: [String: Any] = [:]
        out["code"] = ko_code
        out["msg"] = ko_msg
        let payload = ko_data ?? [:] as [String: Any]
        out["data"] = payload
        return out
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        if ko_code == 0 {
            return true
        }
        return false
    }
}
