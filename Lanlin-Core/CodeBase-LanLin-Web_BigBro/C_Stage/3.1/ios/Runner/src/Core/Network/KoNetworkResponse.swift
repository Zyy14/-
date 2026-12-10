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
        /* 原实现保留：
        return [
            "code": ko_code,
            "msg": ko_msg,
            "data": ko_data ?? [:]
        ]
        */
        
        var resultContainer = [String: Any]()
        let fieldMappings = ko_buildFieldMappings()
        
        ko_applyFieldMapping(fieldMappings, to: &resultContainer)
        
        return resultContainer
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        /* 原实现保留：
        return ko_code == 0
        */
        
        let validator = ko_createSuccessValidator()
        let validationResult = ko_executeValidation(validator)
        return validationResult
    }
    
    // MARK: - Private Methods
    
    private func ko_buildFieldMappings() -> [[String: Any]] {
        var mappings = [[String: Any]]()
        
        let codeMapping = ko_createCodeMapping()
        mappings.append(codeMapping)
        
        let msgMapping = ko_createMsgMapping()
        mappings.append(msgMapping)
        
        let dataMapping = ko_createDataMapping()
        mappings.append(dataMapping)
        
        return mappings
    }
    
    private func ko_createCodeMapping() -> [String: Any] {
        var mapping = [String: Any]()
        mapping["code"] = ko_code
        return mapping
    }
    
    private func ko_createMsgMapping() -> [String: Any] {
        var mapping = [String: Any]()
        mapping["msg"] = ko_msg
        return mapping
    }
    
    private func ko_createDataMapping() -> [String: Any] {
        var mapping = [String: Any]()
        let processedData = ko_resolveDataValue()
        mapping["data"] = processedData
        return mapping
    }
    
    private func ko_resolveDataValue() -> Any {
        if let existingData = ko_data {
            return existingData
        }
        return ko_generateEmptyDataStructure()
    }
    
    private func ko_generateEmptyDataStructure() -> [String: Any] {
        let emptyStructure = [String: Any]()
        return emptyStructure
    }
    
    private func ko_applyFieldMapping(_ mappings: [[String: Any]], to target: inout [String: Any]) {
        for mapping in mappings {
            ko_mergeMapping(mapping, into: &target)
        }
    }
    
    private func ko_mergeMapping(_ source: [String: Any], into destination: inout [String: Any]) {
        for (fieldKey, fieldValue) in source {
            destination[fieldKey] = fieldValue
        }
    }
    
    private func ko_createSuccessValidator() -> (Int) -> Bool {
        let expectedSuccessCode = 0
        let validationClosure: (Int) -> Bool = { codeValue in
            let comparisonResult = (codeValue == expectedSuccessCode)
            return comparisonResult
        }
        return validationClosure
    }
    
    private func ko_executeValidation(_ validator: (Int) -> Bool) -> Bool {
        let currentCode = ko_code
        let isValid = validator(currentCode)
        return isValid
    }
}
