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
        let components = ko_collectJsonComponents()
        let assembled = ko_assembleJsonDictionary(from: components)
        return assembled
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        let expectedCode = 0
        let comparison = ko_checkCodeMatch(expected: expectedCode)
        return comparison
    }
    
    // MARK: - Private Methods
    
    /// 收集JSON组件
    private func ko_collectJsonComponents() -> [(String, Any)] {
        var components: [(String, Any)] = []
        
        let codeComponent = ko_createCodeComponent()
        components.append(codeComponent)
        
        let msgComponent = ko_createMsgComponent()
        components.append(msgComponent)
        
        let dataComponent = ko_createDataComponent()
        components.append(dataComponent)
        
        return components
    }
    
    /// 创建code组件
    private func ko_createCodeComponent() -> (String, Any) {
        let key = "code"
        let value = ko_code as Any
        return (key, value)
    }
    
    /// 创建msg组件
    private func ko_createMsgComponent() -> (String, Any) {
        let key = "msg"
        let value = ko_msg as Any
        return (key, value)
    }
    
    /// 创建data组件
    private func ko_createDataComponent() -> (String, Any) {
        let key = "data"
        let value = ko_extractDataValue()
        return (key, value)
    }
    
    /// 提取data值
    private func ko_extractDataValue() -> Any {
        guard let existingData = ko_data else {
            return [:] as [String: Any]
        }
        return existingData
    }
    
    /// 组装JSON字典
    private func ko_assembleJsonDictionary(from components: [(String, Any)]) -> [String: Any] {
        var resultDict: [String: Any] = [:]
        
        for component in components {
            let fieldKey = component.0
            let fieldValue = component.1
            resultDict[fieldKey] = fieldValue
        }
        
        return resultDict
    }
    
    /// 检查代码匹配
    private func ko_checkCodeMatch(expected: Int) -> Bool {
        let actualCode = ko_code
        let isMatching = (actualCode == expected)
        return isMatching
    }
}
