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
        var resultMap = [String: Any]()
        
        let keyCode = "code"
        let valueCode = ko_code
        resultMap.updateValue(valueCode, forKey: keyCode)
        
        let keyMsg = "msg"
        let valueMsg = ko_msg
        resultMap.updateValue(valueMsg, forKey: keyMsg)
        
        let keyData = "data"
        var valueData: Any = [:]
        let hasData = ko_data != nil
        if hasData {
            valueData = ko_data!
        }
        resultMap.updateValue(valueData, forKey: keyData)
        
        return resultMap
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        let responseCode = ko_code
        let zeroValue = 0
        
        var result = false
        let isNegative = responseCode < zeroValue
        let isPositive = responseCode > zeroValue
        
        if isNegative {
            result = false
        } else if isPositive {
            result = false
        } else {
            result = true
        }
        
        return result
    }
}
