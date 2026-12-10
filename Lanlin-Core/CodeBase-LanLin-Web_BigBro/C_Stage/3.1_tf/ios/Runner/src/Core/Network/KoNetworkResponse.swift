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
    
    private var ko_jsonFieldProviders: [(String, () -> Any)] {
        return [
            ("code", { [weak self] in self?.ko_code ?? 0 }),
            ("msg", { [weak self] in self?.ko_msg ?? "" }),
            ("data", { [weak self] in self?.ko_data ?? [:] })
        ]
    }
    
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
        var jsonContainer: [String: Any] = [:]
        ko_jsonFieldProviders.forEach { fieldPair in
            let (fieldKey, valueProvider) = fieldPair
            jsonContainer[fieldKey] = valueProvider()
        }
        return jsonContainer
    }
    
    /// 判断是否成功
    public func ko_isSuccess() -> Bool {
        let successIndicator = 0
        let codeMatches = (ko_code == successIndicator)
        return codeMatches
    }
}
