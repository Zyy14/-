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
        
        let fieldBuilders: [(String, () -> Any)] = [
            ("code", { self.ko_code }),
            ("msg", { self.ko_msg }),
            ("data", {
                guard let existingData = self.ko_data else {
                    return [String: Any]()
                }
                return existingData
            })
        ]
        
        var assembledResult = [String: Any]()
        fieldBuilders.forEach { pair in
            let fieldKey = pair.0
            let valueProvider = pair.1
            assembledResult[fieldKey] = valueProvider()
        }
        return assembledResult
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        
        switch ko_code {
        case 0:
            return true
        default:
            return false
        }
    }
}
