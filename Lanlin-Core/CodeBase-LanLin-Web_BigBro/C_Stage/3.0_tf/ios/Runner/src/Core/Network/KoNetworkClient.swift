//
//  KoNetworkClient.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// 网络请求客户端
public class KoNetworkClient {
    
    private lazy var ko_requestBuilder: KoNetworkClientRequestBuilder = {
        return KoNetworkClientRequestBuilder(networkClient: self)
    }()
    
    // MARK: - Public Methods
    
    /// 执行POST请求
    public func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoNetworkResponse) -> Void) {
        let targetURL = ko_resolveFullURL(from: url)
        let encKey = ko_determineEncryptionKey(for: url, fullURL: targetURL)
        let finalParams = ko_wrapRequestParameters(base: parameters)
        
        ko_executeRequest(url: targetURL, parameters: finalParams, encryptionKey: encKey, retryRemaining: 3, completion: completion)
    }
    
    /// 解析完整URL
    private func ko_resolveFullURL(from url: String) -> String {
        guard !url.hasPrefix("http") else {
            return url
        }
        
        let isLogPath = url.contains(KoApp.default.ko_logLiveChat)
        let baseURL = isLogPath ? KoApp.default.ko_log : KoApp.default.ko_app
        return String(format: "%@%@", baseURL, url)
    }
    
    /// 确定加密密钥
    private func ko_determineEncryptionKey(for path: String, fullURL: String) -> String {
        let needsHostKey = path.contains(KoApp.default.ko_getConfig)
        if needsHostKey {
            guard let url = URL(string: fullURL) else {
                return ""
            }
            return url.host ?? ""
        }
        return KoApp.default.ko_encKey
    }
    
    /// 包装请求参数
    private func ko_wrapRequestParameters(base: [String: Any]?) -> [String: Any] {
        var wrapped = base ?? [:]
        let headers = ko_requestBuilder.ko_buildHeaders()
        wrapped["http_headers"] = headers
        return wrapped
    }
    
    /// 构建HTTP请求头
    public func ko_buildHeaders() -> [String: String] {
        return ko_requestBuilder.ko_buildHeaders()
    }
    
    /// 构建风控参数
    public func ko_buildRiskParameters() -> [String: Any] {
        return ko_requestBuilder.ko_buildRiskParameters()
    }
    
    // MARK: - Private Methods
    
    /// 执行实际的网络请求
    private func ko_executeRequest(url: String, parameters: [String: Any], encryptionKey: String, retryRemaining: Int, completion: @escaping (KoNetworkResponse) -> Void) {
        let requestBuilder = ko_prepareURLRequest(url: url, parameters: parameters, encryptionKey: encryptionKey)
        
        guard let urlRequest = requestBuilder else {
            var errorInfo: [String: Any] = [:]
            errorInfo["code"] = -100
            errorInfo["msg"] = "encrypt error"
            errorInfo["data"] = nil as Any?
            ko_deliverResponse(info: errorInfo, completion: completion)
            return
        }
        
        var requestContext: [String: Any] = [:]
        requestContext["url"] = url
        requestContext["parameters"] = parameters
        requestContext["encryptionKey"] = encryptionKey
        requestContext["retryRemaining"] = retryRemaining
        
        ko_performNetworkTask(request: urlRequest, context: requestContext, completion: completion)
    }
    
    /// 准备URL请求
    private func ko_prepareURLRequest(url: String, parameters: [String: Any], encryptionKey: String) -> URLRequest? {
        let encryptedData = KoEncryption.ko_aesEncryptToBase64Data(dictionary: parameters, key: encryptionKey)
        
        guard let dataPayload = encryptedData else {
            return nil
        }
        
        let bodyContent = String(data: dataPayload, encoding: .utf8)
        guard let bodyText = bodyContent else {
            return nil
        }
        
        guard let targetURL = URL(string: url) else {
            return nil
        }
        
        var urlRequest = URLRequest(url: targetURL)
        urlRequest.httpMethod = "POST"
        urlRequest.httpBody = bodyText.data(using: .utf8)
        urlRequest.setValue("application/json", forHTTPHeaderField: "Content-Type")
        urlRequest.timeoutInterval = 10
        
        return urlRequest
    }
    
    /// 执行网络任务
    private func ko_performNetworkTask(request: URLRequest, context: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        
        let sessionTask = URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            guard let self = self else { return }
            
            if let networkError = error {
                self.ko_handleNetworkError(error: networkError, context: context, completion: completion)
                return
            }
            
            guard let responseData = data else {
                var errorInfo: [String: Any] = [:]
                errorInfo["code"] = -102
                errorInfo["msg"] = "response error"
                errorInfo["data"] = nil as Any?
                self.ko_deliverResponse(info: errorInfo, completion: completion)
                return
            }
            
            self.ko_processResponseData(data: responseData, context: context, completion: completion)
        }
        
        sessionTask.resume()
    }
    
    /// 处理网络错误
    private func ko_handleNetworkError(error: Error, context: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        
        let retryRemaining = context["retryRemaining"] as? Int ?? 0
        let shouldRetry = (retryRemaining > 1)
        
        if shouldRetry {
            ko_scheduleRetry(context: context, completion: completion)
        } else {
            let errorMessage = error.localizedDescription
            
            var errorInfo: [String: Any] = [:]
            errorInfo["code"] = -101
            errorInfo["msg"] = errorMessage
            errorInfo["data"] = nil as Any?
            
            ko_deliverResponse(info: errorInfo, completion: completion)
        }
    }
    
    /// 处理响应数据
    private func ko_processResponseData(data: Data, context: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        
        guard let rawText = String(data: data, encoding: .utf8) else {
            var errorInfo: [String: Any] = [:]
            errorInfo["code"] = -102
            errorInfo["msg"] = "response error"
            errorInfo["data"] = nil as Any?
            ko_deliverResponse(info: errorInfo, completion: completion)
            return
        }
        
        let encryptionKey = context["encryptionKey"] as? String ?? ""
        let decryptedData = KoEncryption.ko_aesDecryptToJSON(string: rawText, key: encryptionKey)
        
        ko_processDecryptedResponse(json: decryptedData, context: context, completion: completion)
    }
    
    /// 处理解密后的响应
    private func ko_processDecryptedResponse(json: [String: Any]?, context: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        
        let statusCode = json?["code"] as? Int
        let isSuccess = (statusCode == 0)
        
        if isSuccess, let responseJSON = json, let code = statusCode {
            let message = responseJSON["msg"] as? String ?? ""
            let payload = responseJSON["data"]
            
            var responseInfo: [String: Any] = [:]
            responseInfo["code"] = code
            responseInfo["msg"] = message
            responseInfo["data"] = payload
            
            ko_deliverResponse(info: responseInfo, completion: completion)
        } else {
            ko_handleFailedResponse(json: json, context: context, completion: completion)
        }
    }
    
    /// 处理失败的响应
    private func ko_handleFailedResponse(json: [String: Any]?, context: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        let retryRemaining = context["retryRemaining"] as? Int ?? 0
        let shouldRetry = (retryRemaining > 1)
        
        if shouldRetry {
            ko_scheduleRetry(context: context, completion: completion)
        } else {
            let errorCode = json?["code"] as? Int ?? -103
            let errorMessage = json?["msg"] as? String ?? ""
            let errorData = json?["data"]
            
            var responseInfo: [String: Any] = [:]
            responseInfo["code"] = errorCode
            responseInfo["msg"] = errorMessage
            responseInfo["data"] = errorData as Any
            
            ko_deliverResponse(info: responseInfo, completion: completion)
        }
    }
    
    /// 调度重试
    private func ko_scheduleRetry(context: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        let delay = DispatchTime.now() + 1
        let retryRemaining = context["retryRemaining"] as? Int ?? 0
        let nextRetryCount = retryRemaining - 1
        
        let url = context["url"] as? String ?? ""
        let parameters = context["parameters"] as? [String: Any] ?? [:]
        let encryptionKey = context["encryptionKey"] as? String ?? ""
        
        DispatchQueue.main.asyncAfter(deadline: delay) { [weak self] in
            guard let self = self else { return }
            self.ko_executeRequest(url: url, parameters: parameters, encryptionKey: encryptionKey, retryRemaining: nextRetryCount, completion: completion)
        }
    }
    
    /// 传递响应
    private func ko_deliverResponse(info: [String: Any], completion: @escaping (KoNetworkResponse) -> Void) {
        
        let response = KoNetworkResponse()
        response.ko_code = info["code"] as? Int ?? 0
        response.ko_msg = info["msg"] as? String ?? ""
        response.ko_data = info["data"]
        
        DispatchQueue.main.async {
            completion(response)
        }
    }
}
