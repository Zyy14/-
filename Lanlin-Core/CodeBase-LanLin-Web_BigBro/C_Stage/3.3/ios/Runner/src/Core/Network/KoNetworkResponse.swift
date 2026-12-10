//
//  KoNetworkResponse.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 网络响应模型
public class KoNetworkResponse: NSObject {
    
    // MARK: - Properties
    public var ko_code: Int = 0
    public var ko_msg: String = ""
    public var ko_data: Any?
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    public init(code: Int, msg: String, data: Any?) {
        self.ko_code = code
        self.ko_msg = msg
        self.ko_data = data
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 转换为JSON字典
    public func ko_toJson() -> [String: Any] {
        let pairs: [(String, Any)] = [
            ("code", ko_code),
            ("msg", ko_msg),
            ("data", ko_data ?? [:] as [String: Any])
        ]
        return pairs.reduce(into: [String: Any]()) { dict, entry in
            dict[entry.0] = entry.1
        }
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        let successFlag = (ko_code == 0)
        return successFlag
    }
}
