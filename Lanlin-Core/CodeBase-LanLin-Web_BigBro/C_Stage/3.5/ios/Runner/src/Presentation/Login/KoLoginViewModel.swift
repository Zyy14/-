//
//  KoLoginViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 登录ViewModel
public class KoLoginViewModel: KoBaseViewModel {
    
    // MARK: - Properties
    private lazy var ko_authService: KoAuthService = {
        return KoDependencyContainer.default.ko_authService
    }()
    private lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoDependencyContainer.default.ko_analyticsService
    }()
    private lazy var ko_languageService: KoLanguageManager = {
        return KoDependencyContainer.default.ko_languageService
    }()
    
    // MARK: - Outputs
    public var ko_onLoginSuccess: (() -> Void)?
    public var ko_onAutoLoginSuccess: (() -> Void)?
    public var ko_onLoginFailed: ((String) -> Void)?
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 自动登录
    public func ko_performAutoLogin(completion: @escaping ([String: Any]) -> Void) {
        
        ko_prepareLoginExecution()
        
        ko_authService.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            self.ko_finalizeLoginExecution(result, isAutoLogin: true)
            completion(result)
        }
    }
    
    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        
        ko_prepareLoginExecution()
        
        ko_authService.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            self.ko_finalizeLoginExecution(result, isAutoLogin: false)
            completion(result)
        }
    }
    
    // MARK: - Private Methods
    
    /// 准备登录执行
    private func ko_prepareLoginExecution() {
        ko_showLoading()
    }
    
    /// 完成登录执行
    private func ko_finalizeLoginExecution(_ result: [String: Any], isAutoLogin: Bool) {
        
        let isSuccessful = ko_extractLoginSuccess(from: result)
        
        guard isSuccessful else {
            let errorMessage = ko_extractErrorMessage(from: result)
            ko_onLoginFailed?(errorMessage)
            return
        }
        
        ko_trackLoginEvents()
        
        let successHandler: (() -> Void)? = isAutoLogin ? ko_onAutoLoginSuccess : ko_onLoginSuccess
        successHandler?()
    }
    
    /// 提取登录成功状态
    private func ko_extractLoginSuccess(from result: [String: Any]) -> Bool {
        return result["result"] as? Bool ?? false
    }
    
    /// 提取错误信息
    private func ko_extractErrorMessage(from result: [String: Any]) -> String {
        return result["msg"] as? String ?? ""
    }
    
    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        
        let eventHandlers = ko_buildEventHandlerChain()
        eventHandlers.forEach { $0() }
    }
    
    /// 构建事件处理链
    private func ko_buildEventHandlerChain() -> [() -> Void] {
        var handlers: [() -> Void] = []
        
        handlers.append { [weak self] in
            self?.ko_analyticsService.ko_register()
        }
        
        if KoApp.default.ko_isNewUser {
            handlers.append { [weak self] in
                self?.ko_analyticsService.ko_ajRegisterEvent()
            }
        }
        
        handlers.append { [weak self] in
            self?.ko_analyticsService.ko_ajLoginEvent()
        }
        
        return handlers
    }
    
    // MARK: - Translation
    
    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        
        guard ko_validateTranslationPrerequisites() else {
            completion(nil)
            return
        }
        
        let requestContext = ko_buildTranslationContext(content: content)
        
        guard let request = ko_createTranslationRequest(context: requestContext) else {
            completion(nil)
            return
        }
        
        ko_executeTranslationRequest(request, completion: completion)
    }
    
    /// 验证翻译前置条件
    private func ko_validateTranslationPrerequisites() -> Bool {
        let googleKey = KoApp.default.ko_googleKey
        return googleKey.count > 0
    }
    
    /// 构建翻译上下文
    private func ko_buildTranslationContext(content: String) -> [(String, String)] {
        let targetLanguage = ko_languageService.ko_getCurrentLanguageCode()
        return [
            ("key", KoApp.default.ko_googleKey),
            ("target", targetLanguage),
            ("q", content),
            ("format", "text")
        ]
    }
    
    /// 创建翻译请求
    private func ko_createTranslationRequest(context: [(String, String)]) -> URLRequest? {
        var urlComponents = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        
        let queryItems = context.map { pair in
            URLQueryItem(name: pair.0, value: pair.1)
        }
        urlComponents?.queryItems = queryItems
        
        guard let url = urlComponents?.url else {
            return nil
        }
        
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 5
        
        return request
    }
    
    /// 执行翻译请求
    private func ko_executeTranslationRequest(_ request: URLRequest, completion: @escaping (String?) -> Void) {
        let task = URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            self?.ko_handleTranslationResponse(data: data, error: error, completion: completion)
        }
        task.resume()
    }
    
    /// 处理翻译响应
    private func ko_handleTranslationResponse(data: Data?, error: Error?, completion: @escaping (String?) -> Void) {
        let mainThreadCompletion: (String?) -> Void = { result in
            DispatchQueue.main.async {
                completion(result)
            }
        }
        
        guard error == nil else {
            mainThreadCompletion(nil)
            return
        }
        
        guard let responseData = data else {
            mainThreadCompletion(nil)
            return
        }
        
        let translatedText = ko_parseTranslationResponse(responseData)
        mainThreadCompletion(translatedText)
    }
    
    /// 解析翻译响应
    private func ko_parseTranslationResponse(_ data: Data) -> String? {
        do {
            guard let json = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                return nil
            }
            
            guard let dataDict = json["data"] as? [String: Any] else {
                return nil
            }
            
            guard let translations = dataDict["translations"] as? [[String: Any]] else {
                return nil
            }
            
            let translatedText = translations
                .compactMap { $0["translatedText"] as? String }
                .first
            
            guard let result = translatedText, !result.isEmpty else {
                return nil
            }
            
            return result
        } catch {
            return nil
        }
    }
}
