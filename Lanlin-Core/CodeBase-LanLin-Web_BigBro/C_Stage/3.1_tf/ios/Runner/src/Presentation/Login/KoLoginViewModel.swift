//
//  KoLoginViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 登录结果处理器协议
private protocol KoLoginResultProcessor {
    func ko_process(context: KoLoginResultContext)
}

/// 登录结果上下文
private class KoLoginResultContext {
    var ko_result: [String: Any]
    var ko_isSuccess: Bool
    var ko_message: String
    weak var ko_viewModel: KoLoginViewModel?
    var ko_successHandler: (() -> Void)?
    var ko_failureHandler: ((String) -> Void)?
    var ko_completion: (([String: Any]) -> Void)?
    
    init(result: [String: Any], viewModel: KoLoginViewModel?) {
        self.ko_result = result
        self.ko_viewModel = viewModel
        self.ko_isSuccess = (result["result"] as? Bool) ?? false
        self.ko_message = (result["msg"] as? String) ?? ""
    }
}

/// 登录成功处理器
private class KoLoginSuccessProcessor: KoLoginResultProcessor {
    func ko_process(context: KoLoginResultContext) {
        guard context.ko_isSuccess else { return }
        context.ko_viewModel?.ko_trackLoginEvents()
        context.ko_successHandler?()
    }
}

/// 登录失败处理器
private class KoLoginFailureProcessor: KoLoginResultProcessor {
    func ko_process(context: KoLoginResultContext) {
        guard !context.ko_isSuccess else { return }
        context.ko_failureHandler?(context.ko_message)
    }
}

/// 翻译请求构建器
private class KoTranslationRequestBuilder {
    private var ko_baseURL: String = "https://translation.googleapis.com/language/translate/v2"
    private var ko_apiKey: String = ""
    private var ko_targetLang: String = ""
    private var ko_queryText: String = ""
    private var ko_outputFormat: String = "text"
    
    func ko_setApiKey(_ key: String) -> KoTranslationRequestBuilder {
        self.ko_apiKey = key
        return self
    }
    
    func ko_setTargetLanguage(_ lang: String) -> KoTranslationRequestBuilder {
        self.ko_targetLang = lang
        return self
    }
    
    func ko_setQueryText(_ text: String) -> KoTranslationRequestBuilder {
        self.ko_queryText = text
        return self
    }
    
    func ko_build() -> URLRequest? {
        var components = URLComponents(string: ko_baseURL)
        var queryItems: [URLQueryItem] = []
        queryItems.append(URLQueryItem(name: "key", value: ko_apiKey))
        queryItems.append(URLQueryItem(name: "target", value: ko_targetLang))
        queryItems.append(URLQueryItem(name: "q", value: ko_queryText))
        queryItems.append(URLQueryItem(name: "format", value: ko_outputFormat))
        components?.queryItems = queryItems
        
        guard let url = components?.url else { return nil }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 5
        return request
    }
}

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
    
    private lazy var ko_resultProcessors: [KoLoginResultProcessor] = {
        return [KoLoginSuccessProcessor(), KoLoginFailureProcessor()]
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
        ko_showLoading()
        
        let loginHandler: ([String: Any]) -> Void = { [weak self] result in
            guard let self = self else { return }
            
            let context = KoLoginResultContext(result: result, viewModel: self)
            context.ko_successHandler = self.ko_onAutoLoginSuccess
            context.ko_failureHandler = self.ko_onLoginFailed
            context.ko_completion = completion
            
            self.ko_resultProcessors.forEach { processor in
                processor.ko_process(context: context)
            }
            
            completion(result)
        }
        
        ko_authService.ko_autoLogin(completion: loginHandler)
    }
    
    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_showLoading()
        
        ko_authService.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            self.ko_dispatchLoginResult(result, handlers: [
                "success": self.ko_onLoginSuccess,
                "failure": self.ko_onLoginFailed
            ], completion: completion)
        }
    }
    
    // MARK: - Private Methods
    
    /// 分发登录结果
    private func ko_dispatchLoginResult(_ result: [String: Any], handlers: [String: Any?], completion: @escaping ([String: Any]) -> Void) {
        let resultFlag = (result["result"] as? Bool) ?? false
        let errorMessage = (result["msg"] as? String) ?? ""
        
        switch resultFlag {
        case true:
            ko_trackLoginEvents()
            if let successBlock = handlers["success"] as? (() -> Void) {
                successBlock()
            }
        case false:
            if let failBlock = handlers["failure"] as? ((String) -> Void) {
                failBlock(errorMessage)
            }
        }
        
        completion(result)
    }
    
    /// 追踪登录事件
    fileprivate func ko_trackLoginEvents() {
        let eventActions: [(Bool, () -> Void)] = [
            (true, { [weak self] in self?.ko_analyticsService.ko_register() }),
            (KoApp.default.ko_isNewUser, { [weak self] in self?.ko_analyticsService.ko_ajRegisterEvent() }),
            (true, { [weak self] in self?.ko_analyticsService.ko_ajLoginEvent() })
        ]
        
        eventActions.filter { $0.0 }.forEach { $0.1() }
    }
    
    // MARK: - Translation
    
    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        let apiKey = KoApp.default.ko_googleKey
        guard apiKey.count > 0 else {
            completion(nil)
            return
        }
        
        let requestBuilder = KoTranslationRequestBuilder()
            .ko_setApiKey(apiKey)
            .ko_setTargetLanguage(ko_languageService.ko_getCurrentLanguageCode())
            .ko_setQueryText(content)
        
        guard let request = requestBuilder.ko_build() else {
            completion(nil)
            return
        }
        
        ko_executeTranslationRequest(request, completion: completion)
    }
    
    /// 执行翻译请求
    private func ko_executeTranslationRequest(_ request: URLRequest, completion: @escaping (String?) -> Void) {
        let task = URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            self?.ko_processTranslationResponse(data: data, error: error, completion: completion)
        }
        task.resume()
    }
    
    /// 处理翻译响应
    private func ko_processTranslationResponse(data: Data?, error: Error?, completion: @escaping (String?) -> Void) {
        let mainThreadCompletion: (String?) -> Void = { result in
            DispatchQueue.main.async {
                completion(result)
            }
        }
        
        guard error == nil, let responseData = data else {
            mainThreadCompletion(nil)
            return
        }
        
        let translatedText = ko_extractTranslatedText(from: responseData)
        mainThreadCompletion(translatedText)
    }
    
    /// 从响应数据中提取翻译文本
    private func ko_extractTranslatedText(from data: Data) -> String? {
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
            
            let translatedTexts = translations.compactMap { $0["translatedText"] as? String }
            let firstText = translatedTexts.first
            
            if let text = firstText, !text.isEmpty {
                return text
            }
            return nil
        } catch {
            return nil
        }
    }
}
