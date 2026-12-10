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
    
    // MARK: - Private Helper Methods
    
    /// 通过配置字典构建错误对象
    private static func ko_buildFromConfig(_ config: [String: Any]) -> KoNetworkError {
        let code = config["code"] as? Int ?? 0
        let message = config["message"] as? String ?? ""
        return KoNetworkError(code: code, message: message)
    }
    
    /// 应用错误转换器生成错误对象
    private static func ko_applyTransformer(_ transformer: () -> (Int, String)) -> KoNetworkError {
        let result = transformer()
        return KoNetworkError(code: result.0, message: result.1)
    }
    
    // MARK: - Factory Methods
    
    /// 创建加密错误
    public static func ko_createEncryptError() -> KoNetworkError {
        
        let config: [String: Any] = ["code": ko_encryptError, "message": "encrypt error"]
        return ko_buildFromConfig(config)
    }
    
    /// 创建网络错误
    public static func ko_createNetworkError(message: String) -> KoNetworkError {
        
        let capturedMessage = message
        return ko_applyTransformer {
            return (ko_networkError, capturedMessage)
        }
    }
    
    /// 创建响应错误
    public static func ko_createResponseError() -> KoNetworkError {
        
        let errorInstance = KoNetworkError(code: 0, message: "")
        errorInstance.ko_code = ko_responseError
        errorInstance.ko_message = "response error"
        return errorInstance
    }
    
    /// 创建解密错误
    public static func ko_createDecryptError() -> KoNetworkError {
        
        var components: [String: Any] = [:]
        components["code"] = ko_decryptError
        components["message"] = "decrypt error"
        return ko_buildFromConfig(components)
    }
}
