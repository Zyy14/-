//
//  KoNetworkError.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 网络错误类
public class KoNetworkError: NSObject {
    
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
        let code = ko_errorCodeForKey("encrypt")
        let message = ko_defaultMessageForKey("encrypt")
        return ko_createWithCodeAndMessage(code: code, message: message)
    }
    
    /// 创建网络错误
    public static func ko_createNetworkError(message: String) -> KoNetworkError {
        let code = ko_errorCodeForKey("network")
        return ko_createWithCodeAndMessage(code: code, message: message)
    }
    
    /// 创建响应错误
    public static func ko_createResponseError() -> KoNetworkError {
        let code = ko_errorCodeForKey("response")
        let message = ko_defaultMessageForKey("response")
        return ko_createWithCodeAndMessage(code: code, message: message)
    }
    
    /// 创建解密错误
    public static func ko_createDecryptError() -> KoNetworkError {
        let code = ko_errorCodeForKey("decrypt")
        let message = ko_defaultMessageForKey("decrypt")
        return ko_createWithCodeAndMessage(code: code, message: message)
    }
    
    private static func ko_errorCodeForKey(_ key: String) -> Int {
        if key == "encrypt" { return -500 }
        if key == "network" { return -501 }
        if key == "response" { return -502 }
        if key == "decrypt" { return -503 }
        return 0
    }
    
    private static func ko_defaultMessageForKey(_ key: String) -> String {
        if key == "encrypt" { return "encrypt error" }
        if key == "network" { return "" }
        if key == "response" { return "response error" }
        if key == "decrypt" { return "decrypt error" }
        return ""
    }
    
    private static func ko_createWithCodeAndMessage(code: Int, message: String) -> KoNetworkError {
        return KoNetworkError(code: code, message: message)
    }
}
