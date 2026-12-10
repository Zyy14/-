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
    
    // MARK: - Initialization
    public init(code: Int, message: String) {
        self.ko_code = code
        self.ko_message = message
        super.init()
    }
    
    // MARK: - Factory Methods
    
    /// 创建加密错误
    public static func ko_createEncryptError() -> KoNetworkError {
        return ko_buildError(code: ko_encryptError, msg: "encrypt error")
    }
    
    /// 创建网络错误
    public static func ko_createNetworkError(message: String) -> KoNetworkError {
        return ko_buildError(code: ko_networkError, msg: message)
    }
    
    /// 创建响应错误
    public static func ko_createResponseError() -> KoNetworkError {
        return ko_buildError(code: ko_responseError, msg: "response error")
    }
    
    /// 创建解密错误
    public static func ko_createDecryptError() -> KoNetworkError {
        return ko_buildError(code: ko_decryptError, msg: "decrypt error")
    }
    
    /// 通用错误构建
    private static func ko_buildError(code: Int, msg: String) -> KoNetworkError {
        let instance = KoNetworkError(code: code, message: msg)
        return instance
    }
}
