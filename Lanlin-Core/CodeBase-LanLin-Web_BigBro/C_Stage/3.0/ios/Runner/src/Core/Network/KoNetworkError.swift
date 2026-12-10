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
    public static let ko_encryptError: Int = -1000
    public static let ko_networkError: Int = -1001
    public static let ko_responseError: Int = -1002
    public static let ko_decryptError: Int = -1003
    
    // MARK: - Properties
    public var ko_code: Int = 0
    public var ko_message: String = ""
    
    // MARK: - Initialization
    public init(code: Int, message: String) {
        self.ko_code = code
        self.ko_message = message
        super.init()
    }
    
    // MARK: - Factory Methods
    
    /// 创建加密错误
    public static func ko_createEncryptError() -> KoNetworkError {
        return KoNetworkError(code: ko_encryptError, message: "encrypt error")
    }
    
    /// 创建网络错误
    public static func ko_createNetworkError(message: String) -> KoNetworkError {
        return KoNetworkError(code: ko_networkError, message: message)
    }
    
    /// 创建响应错误
    public static func ko_createResponseError() -> KoNetworkError {
        return KoNetworkError(code: ko_responseError, message: "response error")
    }
    
    /// 创建解密错误
    public static func ko_createDecryptError() -> KoNetworkError {
        return KoNetworkError(code: ko_decryptError, message: "decrypt error")
    }
}
