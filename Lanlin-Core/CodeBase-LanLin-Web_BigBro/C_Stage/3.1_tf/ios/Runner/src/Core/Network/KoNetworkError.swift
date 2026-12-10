//
//  KoNetworkError.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 网络错误类
public class KoNetworkError: NSObject {
    
    // MARK: - Error Codes
    public static let ko_encryptError: Int = -100
    public static let ko_networkError: Int = -101
    public static let ko_responseError: Int = -102
    public static let ko_decryptError: Int = -103
    
    // MARK: - Properties
    public var ko_code: Int = 0
    public var ko_message: String = ""
    
    private static var ko_errorFactoryTable: [String: () -> KoNetworkError] {
        return [
            "encrypt": { KoNetworkError(code: ko_encryptError, message: "encrypt error") },
            "network": { KoNetworkError(code: ko_networkError, message: "") },
            "response": { KoNetworkError(code: ko_responseError, message: "response error") },
            "decrypt": { KoNetworkError(code: ko_decryptError, message: "decrypt error") }
        ]
    }
    
    // MARK: - Initialization
    public init(code: Int, message: String) {
        self.ko_code = code
        self.ko_message = message
        super.init()
    }
    
    // MARK: - Factory Methods
    
    /// 创建加密错误
    public static func ko_createEncryptError() -> KoNetworkError {
        return ko_produceError(config: ["type": "encrypt"])
    }
    
    /// 创建网络错误
    public static func ko_createNetworkError(message: String) -> KoNetworkError {
        let baseError = ko_produceError(config: ["type": "network"])
        baseError.ko_message = message
        return baseError
    }
    
    /// 创建响应错误
    public static func ko_createResponseError() -> KoNetworkError {
        return ko_produceError(config: ["type": "response"])
    }
    
    /// 创建解密错误
    public static func ko_createDecryptError() -> KoNetworkError {
        return ko_produceError(config: ["type": "decrypt"])
    }
    
    /// 通过配置生产错误对象
    private static func ko_produceError(config: [String: String]) -> KoNetworkError {
        let errorType = config["type"] ?? ""
        let factoryBlock = ko_errorFactoryTable[errorType]
        guard let producer = factoryBlock else {
            return KoNetworkError(code: 0, message: "")
        }
        return producer()
    }
}
