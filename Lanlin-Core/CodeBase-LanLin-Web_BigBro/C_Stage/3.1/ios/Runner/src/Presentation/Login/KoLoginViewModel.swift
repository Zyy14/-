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
    
    private var ko_loginContextCache: [String: Any] = [:]
    private var ko_pendingAuthActions: [(([String: Any]) -> Void)] = []
    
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
        /* 原实现：
        ko_showLoading()
        ko_authService.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            self.ko_hideLoading()
            let success = result["result"] as? Bool ?? false
            if success {
                self.ko_trackLoginEvents()
                self.ko_onAutoLoginSuccess?()
            } else {
                let message = result["msg"] as? String ?? ""
                self.ko_onLoginFailed?(message)
            }
            completion(result)
        }
        */
        
        let authContext = ko_createAuthenticationContext(isAutoMode: true, inviteCode: nil)
        ko_executeLoginSequence(context: authContext, completion: completion)
    }
    
    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        /* 原实现：
        ko_showLoading()
        ko_authService.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            self.ko_hideLoading()
            let success = result["result"] as? Bool ?? false
            if success {
                self.ko_trackLoginEvents()
                self.ko_onLoginSuccess?()
            } else {
                let message = result["msg"] as? String ?? ""
                self.ko_onLoginFailed?(message)
            }
            completion(result)
        }
        */
        
        let authContext = ko_createAuthenticationContext(isAutoMode: false, inviteCode: inviteCode)
        ko_executeLoginSequence(context: authContext, completion: completion)
    }
    
    // MARK: - Private Methods
    
    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        /* 原实现：
        ko_analyticsService.ko_register()
        if KoApp.default.ko_isNewUser {
            ko_analyticsService.ko_ajRegisterEvent()
        }
        ko_analyticsService.ko_ajLoginEvent()
        */
        
        let eventChain = ko_buildAnalyticsEventChain()
        ko_executeAnalyticsChain(eventChain)
    }
    
    // MARK: - Translation
    
    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        /* 原实现：
        if KoApp.default.ko_googleKey.count <= 0 {
            completion(nil)
            return
        }
        let targetLanguage = ko_languageService.ko_getCurrentLanguageCode()
        var urlComponents = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        urlComponents?.queryItems = [
            URLQueryItem(name: "key", value: KoApp.default.ko_googleKey),
            URLQueryItem(name: "target", value: targetLanguage),
            URLQueryItem(name: "q", value: content),
            URLQueryItem(name: "format", value: "text")
        ]
        guard let url = urlComponents?.url else {
            completion(nil)
            return
        }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 5
        let task = URLSession.shared.dataTask(with: request) { data, response, error in
            if let _ = error {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            guard let data = data else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            do {
                if let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let dataDict = json["data"] as? [String: Any],
                   let translations = dataDict["translations"] as? [[String: Any]] {
                    var resultString = ""
                    for translation in translations {
                        if let translatedText = translation["translatedText"] as? String {
                            resultString = translatedText
                            break
                        }
                    }
                    DispatchQueue.main.async {
                        completion(resultString.isEmpty ? nil : resultString)
                    }
                } else {
                    DispatchQueue.main.async { completion(nil) }
                }
            } catch {
                DispatchQueue.main.async { completion(nil) }
            }
        }
        task.resume()
        */
        
        let translationConfig = ko_validateAndBuildTranslationConfig(content)
        guard let validConfig = translationConfig else {
            completion(nil)
            return
        }
        
        ko_performTranslationRequest(validConfig, completion: completion)
    }
    
    // MARK: - Authentication Helpers
    
    /// 创建认证上下文
    private func ko_createAuthenticationContext(isAutoMode: Bool, inviteCode: String?) -> [String: Any] {
        var contextData: [String: Any] = [:]
        contextData["autoMode"] = isAutoMode
        if let code = inviteCode {
            contextData["inviteCode"] = code
        }
        contextData["timestamp"] = Date().timeIntervalSince1970
        return contextData
    }
    
    /// 执行登录序列
    private func ko_executeLoginSequence(context: [String: Any], completion: @escaping ([String: Any]) -> Void) {
        let isAutoMode = context["autoMode"] as? Bool ?? false
        let inviteCode = context["inviteCode"] as? String
        
        ko_showLoading()
        
        let authHandler: (([String: Any]) -> Void) = { [weak self] authResult in
            guard let self = self else { return }
//            self.ko_hideLoading()
            self.ko_processAuthenticationResult(authResult, isAutoMode: isAutoMode)
            completion(authResult)
        }
        
        if isAutoMode {
            ko_authService.ko_autoLogin(completion: authHandler)
        } else {
            ko_authService.ko_manualLogin(inviteCode: inviteCode, completion: authHandler)
        }
    }
    
    /// 处理认证结果
    private func ko_processAuthenticationResult(_ result: [String: Any], isAutoMode: Bool) {
        let resultValue = result["result"] as? Bool ?? false
        
        guard resultValue else {
            let errorMessage = result["msg"] as? String ?? ""
            ko_onLoginFailed?(errorMessage)
            return
        }
        
        ko_trackLoginEvents()
        
        if isAutoMode {
            ko_onAutoLoginSuccess?()
        } else {
            ko_onLoginSuccess?()
        }
    }
    
    /// 构建分析事件链
    private func ko_buildAnalyticsEventChain() -> [[String: Any]] {
        var eventChain: [[String: Any]] = []
        
        var baseEvent: [String: Any] = [:]
        baseEvent["type"] = "register"
        baseEvent["priority"] = 1
        eventChain.append(baseEvent)
        
        let shouldTrackNewUser = KoApp.default.ko_isNewUser
        if shouldTrackNewUser {
            var newUserEvent: [String: Any] = [:]
            newUserEvent["type"] = "ajRegister"
            newUserEvent["priority"] = 2
            eventChain.append(newUserEvent)
        }
        
        var loginEvent: [String: Any] = [:]
        loginEvent["type"] = "ajLogin"
        loginEvent["priority"] = 3
        eventChain.append(loginEvent)
        
        return eventChain
    }
    
    /// 执行分析链
    private func ko_executeAnalyticsChain(_ chain: [[String: Any]]) {
        let sortedChain = chain.sorted { eventA, eventB in
            let priorityA = eventA["priority"] as? Int ?? 0
            let priorityB = eventB["priority"] as? Int ?? 0
            return priorityA < priorityB
        }
        
        for eventConfig in sortedChain {
            guard let eventType = eventConfig["type"] as? String else { continue }
            ko_dispatchAnalyticsEvent(eventType)
        }
    }
    
    /// 分发分析事件
    private func ko_dispatchAnalyticsEvent(_ eventType: String) {
        if eventType == "register" {
            ko_analyticsService.ko_register()
        } else if eventType == "ajRegister" {
            ko_analyticsService.ko_ajRegisterEvent()
        } else if eventType == "ajLogin" {
            ko_analyticsService.ko_ajLoginEvent()
        }
    }
    
    // MARK: - Translation Helpers
    
    /// 验证并构建翻译配置
    private func ko_validateAndBuildTranslationConfig(_ content: String) -> [String: Any]? {
        let apiKey = KoApp.default.ko_googleKey
        guard apiKey.count > 0 else { return nil }
        
        let targetLang = ko_languageService.ko_getCurrentLanguageCode()
        
        var configMap: [String: Any] = [:]
        configMap["apiKey"] = apiKey
        configMap["targetLanguage"] = targetLang
        configMap["sourceText"] = content
        configMap["format"] = "text"
        
        return configMap
    }
    
    /// 执行翻译请求
    private func ko_performTranslationRequest(_ config: [String: Any], completion: @escaping (String?) -> Void) {
        let requestURL = ko_assembleTranslationURL(config)
        guard let validURL = requestURL else {
            completion(nil)
            return
        }
        
        let networkRequest = ko_buildNetworkRequest(validURL)
        ko_executeNetworkTask(networkRequest, completion: completion)
    }
    
    /// 组装翻译URL
    private func ko_assembleTranslationURL(_ config: [String: Any]) -> URL? {
        let baseURLString = "https://translation.googleapis.com/language/translate/v2"
        var components = URLComponents(string: baseURLString)
        
        var queryArray: [URLQueryItem] = []
        
        if let apiKey = config["apiKey"] as? String {
            queryArray.append(URLQueryItem(name: "key", value: apiKey))
        }
        
        if let targetLang = config["targetLanguage"] as? String {
            queryArray.append(URLQueryItem(name: "target", value: targetLang))
        }
        
        if let sourceText = config["sourceText"] as? String {
            queryArray.append(URLQueryItem(name: "q", value: sourceText))
        }
        
        if let format = config["format"] as? String {
            queryArray.append(URLQueryItem(name: "format", value: format))
        }
        
        components?.queryItems = queryArray
        return components?.url
    }
    
    /// 构建网络请求
    private func ko_buildNetworkRequest(_ url: URL) -> URLRequest {
        var networkRequest = URLRequest(url: url)
        networkRequest.httpMethod = "GET"
        networkRequest.timeoutInterval = 5
        return networkRequest
    }
    
    /// 执行网络任务
    private func ko_executeNetworkTask(_ request: URLRequest, completion: @escaping (String?) -> Void) {
        let sessionTask = URLSession.shared.dataTask(with: request) { responseData, response, error in
            let parseResult = KoLoginViewModel.ko_parseTranslationData(responseData, error: error)
            DispatchQueue.main.async {
                completion(parseResult)
            }
        }
        sessionTask.resume()
    }
    
    /// 解析翻译数据（静态方法）
    private static func ko_parseTranslationData(_ data: Data?, error: Error?) -> String? {
        guard error == nil else { return nil }
        guard let validData = data else { return nil }
        
        do {
            let jsonObject = try JSONSerialization.jsonObject(with: validData)
            guard let jsonDict = jsonObject as? [String: Any] else { return nil }
            guard let dataSection = jsonDict["data"] as? [String: Any] else { return nil }
            guard let translationsArray = dataSection["translations"] as? [[String: Any]] else { return nil }
            
            for translationItem in translationsArray {
                if let translatedText = translationItem["translatedText"] as? String {
                    return translatedText.isEmpty ? nil : translatedText
                }
            }
            return nil
        } catch {
            return nil
        }
    }
    
}
