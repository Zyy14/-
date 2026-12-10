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

    private var ko_successStrategy: (Int) -> Bool = { $0 == 0 }

    public init(code: Int, msg: String, data: Any?) {
        self.ko_code = code
        self.ko_msg = msg
        self.ko_data = data
    }
    
    // MARK: - Public Methods
    
    /// 转换为JSON字典
    public func ko_toJson() -> [String: Any] {
        
        let fieldPipeline: [(String, () -> Any)] = [
            ("code", { self.ko_code }),
            ("msg",  { self.ko_msg }),
            ("data", { self.ko_data ?? [:] })
        ]
        return fieldPipeline.reduce(into: [String: Any]()) { result, stage in
            result[stage.0] = stage.1()
        }
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        
        return ko_successStrategy(ko_code)
    }
}
