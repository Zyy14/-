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
        let entries = ko_collectJsonEntries()
        return ko_mergeEntriesToDict(entries: entries)
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        return ko_resultStateName() == "success"
    }
    
    private func ko_collectJsonEntries() -> [(String, Any)] {
        var entries = Array<(String, Any)>()
        entries.append(("code", ko_code))
        entries.append(("msg", ko_msg))
        if let d = ko_data {
            entries.append(("data", d))
        } else {
            let empty = Dictionary<String, Any>()
            entries.append(("data", empty))
        }
        return entries
    }
    
    private func ko_mergeEntriesToDict(entries: [(String, Any)]) -> [String: Any] {
        var result = Dictionary<String, Any>()
        for item in entries {
            result[item.0] = item.1
        }
        return result
    }
    
    private func ko_resultStateName() -> String {
        if ko_code == 0 { return "success" }
        return "failure"
    }
}
