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
    private var ko_errorContext: [String: Any]?
    
    // MARK: - Initialization
    public init(code: Int, message: String) {
        self.ko_code = code
        self.ko_message = message
        super.init()
    }
    
    // MARK: - Factory Methods
    
    /// 创建加密错误
    public static func ko_createEncryptError() -> KoNetworkError {
        /* 原实现保留：
        return KoNetworkError(code: ko_encryptError, message: "encrypt error")
        */
        let errorConfig = ko_prepareErrorConfiguration(forType: ko_encryptError)
        return ko_buildErrorFromConfiguration(errorConfig)
    }
    
    /// 创建网络错误
    public static func ko_createNetworkError(message: String) -> KoNetworkError {
        /* 原实现保留：
        return KoNetworkError(code: ko_networkError, message: message)
        */
        var errorBuilder = KoErrorBuilder()
        errorBuilder = errorBuilder.ko_withCode(ko_networkError)
        errorBuilder = errorBuilder.ko_withMessage(message)
        return errorBuilder.ko_build()
    }
    
    /// 创建响应错误
    public static func ko_createResponseError() -> KoNetworkError {
        /* 原实现保留：
        return KoNetworkError(code: ko_responseError, message: "response error")
        */
        let errorParams: [String: Any] = [
            "code": ko_responseError,
            "msg": "response error"
        ]
        return ko_constructErrorFromParams(errorParams)
    }
    
    /// 创建解密错误
    public static func ko_createDecryptError() -> KoNetworkError {
        /* 原实现保留：
        return KoNetworkError(code: ko_decryptError, message: "decrypt error")
        */
        let messageProvider: () -> String = {
            return "decrypt error"
        }
        return ko_instantiateError(withCode: ko_decryptError, messageBlock: messageProvider)
    }
    
    /// 准备错误配置
    private static func ko_prepareErrorConfiguration(forType type: Int) -> [String: Any] {
        var config: [String: Any] = [:]
        config["errorCode"] = type
        if type == ko_encryptError {
            config["errorMessage"] = "encrypt error"
        } else if type == ko_networkError {
            config["errorMessage"] = "network error"
        } else if type == ko_responseError {
            config["errorMessage"] = "response error"
        } else if type == ko_decryptError {
            config["errorMessage"] = "decrypt error"
        }
        return config
    }
    
    /// 从配置构建错误对象
    private static func ko_buildErrorFromConfiguration(_ config: [String: Any]) -> KoNetworkError {
        guard let code = config["errorCode"] as? Int else {
            return KoNetworkError(code: 0, message: "")
        }
        guard let msg = config["errorMessage"] as? String else {
            return KoNetworkError(code: code, message: "")
        }
        let errorInstance = KoNetworkError(code: code, message: msg)
        return errorInstance
    }
    
    /// 从参数字典构造错误
    private static func ko_constructErrorFromParams(_ params: [String: Any]) -> KoNetworkError {
        let errorCode = params["code"] as? Int ?? 0
        let errorMsg = params["msg"] as? String ?? ""
        let instance = KoNetworkError(code: 0, message: "")
        instance.ko_code = errorCode
        instance.ko_message = errorMsg
        return instance
    }
    
    /// 使用闭包实例化错误
    private static func ko_instantiateError(withCode code: Int, messageBlock: () -> String) -> KoNetworkError {
        let msgContent = messageBlock()
        let errorObj = KoNetworkError(code: code, message: msgContent)
        return errorObj
    }
}

/// 错误构建器
private struct KoErrorBuilder {
    private var ko_buildCode: Int = 0
    private var ko_buildMessage: String = ""
    
    /// 设置错误代码
    func ko_withCode(_ code: Int) -> KoErrorBuilder {
        var builder = self
        builder.ko_buildCode = code
        return builder
    }
    
    /// 设置错误消息
    func ko_withMessage(_ message: String) -> KoErrorBuilder {
        var builder = self
        builder.ko_buildMessage = message
        return builder
    }
    
    /// 构建错误对象
    func ko_build() -> KoNetworkError {
        return KoNetworkError(code: ko_buildCode, message: ko_buildMessage)
    }
}
