//
//  KoNetworkResponse.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 响应字段装配器
private class KoResponseAssembler {
    private var ko_store: [String: Any] = [:]

    /// 写入一个字段
    @discardableResult
    func ko_put(key: String, value: Any) -> KoResponseAssembler {
        ko_store[key] = value
        return self
    }

    /// 输出最终字典
    func ko_build() -> [String: Any] {
        return ko_store
    }
}

/// 响应成功策略层
private class KoSuccessEvaluator {
    private let ko_successCode: Int

    init(successCode: Int) {
        self.ko_successCode = successCode
    }

    /// 与目标 code 对比
    func ko_evaluate(code: Int) -> Bool {
        let diff = code - ko_successCode
        return diff == 0
    }
}

/// 网络响应模型
public class KoNetworkResponse {
    
    // MARK: - Properties
    public var ko_code: Int = 0
    public var ko_msg: String = ""
    public var ko_data: Any?

    private let ko_evaluator = KoSuccessEvaluator(successCode: 0)
    
    public init(code: Int, msg: String, data: Any?) {
        self.ko_code = code
        self.ko_msg = msg
        self.ko_data = data
    }
    
    // MARK: - Public Methods
    
    /// 转换为JSON字典
    public func ko_toJson() -> [String: Any] {
        let safeData: Any = ko_data ?? [:]
        return KoResponseAssembler()
            .ko_put(key: "code", value: ko_code)
            .ko_put(key: "msg", value: ko_msg)
            .ko_put(key: "data", value: safeData)
            .ko_build()
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        return ko_evaluator.ko_evaluate(code: ko_code)
    }
}
