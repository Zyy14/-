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
        ko_showLoading()
        
        let authService = ko_authService
        authService.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            
//            self.ko_hideLoading()
            
            let parseResult = self.ko_parseLoginResponse(response: result)
            self.ko_processAutoLoginResult(parsed: parseResult)
            
            completion(result)
        }
    }
    
    /// Parse login response
    private func ko_parseLoginResponse(response: [String: Any]) -> (isSuccess: Bool, errorMessage: String) {
        let resultValue = response["result"] as? Bool
        let successFlag = resultValue ?? false
        
        let messageValue = response["msg"] as? String
        let errorText = messageValue ?? ""
        
        return (isSuccess: successFlag, errorMessage: errorText)
    }
    
    /// Process auto login result
    private func ko_processAutoLoginResult(parsed: (isSuccess: Bool, errorMessage: String)) {
        let isSuccessful = parsed.isSuccess
        
        if isSuccessful {
            ko_trackLoginEvents()
            
            let successCallback = ko_onAutoLoginSuccess
            if successCallback != nil {
                successCallback!()
            }
        }
        
        if !isSuccessful {
            let errorMsg = parsed.errorMessage
            let failureCallback = ko_onLoginFailed
            if failureCallback != nil {
                failureCallback!(errorMsg)
            }
        }
    }
    
    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_showLoading()
        
        let authService = ko_authService
        authService.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            
//            self.ko_hideLoading()
            
            let parseResult = self.ko_parseLoginResponse(response: result)
            self.ko_processManualLoginResult(parsed: parseResult)
            
            completion(result)
        }
    }
    
    /// Process manual login result
    private func ko_processManualLoginResult(parsed: (isSuccess: Bool, errorMessage: String)) {
        let isSuccessful = parsed.isSuccess
        
        if isSuccessful {
            ko_trackLoginEvents()
            
            let successCallback = ko_onLoginSuccess
            if successCallback != nil {
                successCallback!()
            }
        }
        
        if !isSuccessful {
            let errorMsg = parsed.errorMessage
            let failureCallback = ko_onLoginFailed
            if failureCallback != nil {
                failureCallback!(errorMsg)
            }
        }
    }
    
    // MARK: - Private Methods
    
    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        let eventSequence = ko_buildEventSequence()
        ko_executeEventSequence(events: eventSequence)
    }
    
    /// Build event sequence
    private func ko_buildEventSequence() -> [String] {
        var sequence: [String] = []
        sequence.append("register")
        
        let isNewUser = KoApp.default.ko_isNewUser
        if isNewUser {
            sequence.append("ajRegister")
        }
        
        sequence.append("ajLogin")
        return sequence
    }
    
    /// Execute event sequence
    private func ko_executeEventSequence(events: [String]) {
        let analytics = ko_analyticsService
        
        for eventType in events {
            let isRegister = (eventType == "register")
            let isAjRegister = (eventType == "ajRegister")
            let isAjLogin = (eventType == "ajLogin")
            
            if isRegister {
                analytics.ko_register()
            }
            if isAjRegister {
                analytics.ko_ajRegisterEvent()
            }
            if isAjLogin {
                analytics.ko_ajLoginEvent()
            }
        }
    }
    
    // MARK: - Translation
    
    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        let apiKey = KoApp.default.ko_googleKey
        let keyLength = apiKey.count
        
        if keyLength <= 0 {
            completion(nil)
            return
        }
        
        let urlBuildResult = ko_buildTranslationURL(text: content)
        if !urlBuildResult.isValid {
            completion(nil)
            return
        }
        
        ko_executeTranslationRequest(targetURL: urlBuildResult.url, completion: completion)
    }
    
    /// Build translation URL
    private func ko_buildTranslationURL(text: String) -> (isValid: Bool, url: URL?) {
        let targetLang = ko_languageService.ko_getCurrentLanguageCode()
        let baseURLString = "https://translation.googleapis.com/language/translate/v2"
        
        var components = URLComponents(string: baseURLString)
        
        let apiKey = KoApp.default.ko_googleKey
        var queryItems: [URLQueryItem] = []
        
        let keyItem = URLQueryItem(name: "key", value: apiKey)
        queryItems.append(keyItem)
        
        let targetItem = URLQueryItem(name: "target", value: targetLang)
        queryItems.append(targetItem)
        
        let queryItem = URLQueryItem(name: "q", value: text)
        queryItems.append(queryItem)
        
        let formatItem = URLQueryItem(name: "format", value: "text")
        queryItems.append(formatItem)
        
        components?.queryItems = queryItems
        
        let finalURL = components?.url
        if finalURL == nil {
            return (isValid: false, url: nil)
        }
        
        return (isValid: true, url: finalURL)
    }
    
    /// Execute translation request
    private func ko_executeTranslationRequest(targetURL: URL?, completion: @escaping (String?) -> Void) {
        var request = URLRequest(url: targetURL!)
        request.httpMethod = "GET"
        request.timeoutInterval = 5
        
        let session = URLSession.shared
        let task = session.dataTask(with: request) { [weak self] data, response, error in
            guard let self = self else { return }
            
            let errorExists = (error != nil)
            if errorExists {
                DispatchQueue.main.async {
                    completion(nil)
                }
                return
            }
            
            let dataExists = (data != nil)
            if !dataExists {
                DispatchQueue.main.async {
                    completion(nil)
                }
                return
            }
            
            let parseResult = self.ko_parseTranslationData(rawData: data!)
            DispatchQueue.main.async {
                completion(parseResult)
            }
        }
        
        task.resume()
    }
    
    /// Parse translation data
    private func ko_parseTranslationData(rawData: Data) -> String? {
        var jsonObject: Any?
        
        do {
            jsonObject = try JSONSerialization.jsonObject(with: rawData)
        } catch {
            return nil
        }
        
        let rootDict = jsonObject as? [String: Any]
        if rootDict == nil {
            return nil
        }
        
        let dataDict = rootDict!["data"] as? [String: Any]
        if dataDict == nil {
            return nil
        }
        
        let translationsArray = dataDict!["translations"] as? [[String: Any]]
        if translationsArray == nil {
            return nil
        }
        
        var resultText = ""
        for translationItem in translationsArray! {
            let textValue = translationItem["translatedText"] as? String
            
            if textValue != nil {
                resultText = textValue!
                break
            }
        }
        
        let isEmpty = resultText.isEmpty
        if isEmpty {
            return nil
        }
        
        return resultText
    }
}
