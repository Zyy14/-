//
//  KoLoginViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 登录ViewModel
public class KoLoginViewModel: NSObject {
    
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
    
    public var ko_onError: ((String) -> Void)?
    public var ko_onLoading: ((Bool) -> Void)?
    
    // MARK: - Outputs
    public var ko_onLoginSuccess: (() -> Void)?
    public var ko_onAutoLoginSuccess: (() -> Void)?
    public var ko_onLoginFailed: ((String) -> Void)?
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Loading & Error
    
    /// 显示加载状态
    public func ko_showLoading() {
        if let loadingHandler = ko_onLoading {
            loadingHandler(true)
        }
    }
    
    /// 隐藏加载状态
    public func ko_hideLoading() {
        if let loadingHandler = ko_onLoading {
            loadingHandler(false)
        }
    }
    
    /// 显示错误
    public func ko_showError(message: String) {
        if let errorHandler = ko_onError {
            errorHandler(message)
        }
    }
    
    // MARK: - Public Methods
    
    /// 自动登录
    public func ko_performAutoLogin(completion: @escaping ([String: Any]) -> Void) {
        ko_showLoading()
        
        ko_authService.ko_autoLogin { [weak self] response in
            guard let self = self else { return }
            
            defer {
                completion(response)
            }
            
            let loginSuccess = response["result"] as? Bool ?? false
            
            if loginSuccess {
                self.ko_trackLoginEvents()
                self.ko_onAutoLoginSuccess?()
            } else {
                let errorMsg = response["msg"] as? String ?? ""
                self.ko_onLoginFailed?(errorMsg)
            }
        }
    }
    
    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_showLoading()
        
        ko_authService.ko_manualLogin(inviteCode: inviteCode) { [weak self] response in
            guard let self = self else { return }
            
            defer {
                completion(response)
            }
            
            let loginSuccess = response["result"] as? Bool ?? false
            
            if loginSuccess {
                self.ko_trackLoginEvents()
                self.ko_onLoginSuccess?()
            } else {
                let errorMsg = response["msg"] as? String ?? ""
                self.ko_onLoginFailed?(errorMsg)
            }
        }
    }
    
    // MARK: - Private Methods
    
    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        let analyticsEvents: [() -> Void] = [
            { [weak self] in self?.ko_analyticsService.ko_register() },
            { [weak self] in
                guard KoApp.default.ko_isNewUser else { return }
                self?.ko_analyticsService.ko_ajRegisterEvent()
            },
            { [weak self] in self?.ko_analyticsService.ko_ajLoginEvent() }
        ]
        
        analyticsEvents.forEach { $0() }
    }
    
    // MARK: - Translation
    
    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        let apiKey = KoApp.default.ko_googleKey
        guard !apiKey.isEmpty else {
            completion(nil)
            return
        }
        
        let targetLang = ko_languageService.ko_getCurrentLanguageCode()
        let baseURL = "https://translation.googleapis.com/language/translate/v2"
        
        guard let urlComponents = URLComponents(string: baseURL) else {
            completion(nil)
            return
        }
        
        var components = urlComponents
        components.queryItems = [
            URLQueryItem(name: "key", value: apiKey),
            URLQueryItem(name: "target", value: targetLang),
            URLQueryItem(name: "q", value: content),
            URLQueryItem(name: "format", value: "text")
        ]
        
        guard let requestURL = components.url else {
            completion(nil)
            return
        }
        
        var urlRequest = URLRequest(url: requestURL)
        urlRequest.httpMethod = "GET"
        urlRequest.timeoutInterval = 5
        
        let dataTask = URLSession.shared.dataTask(with: urlRequest) { [weak self] responseData, urlResponse, requestError in
            guard requestError == nil, let responseData = responseData else {
                DispatchQueue.main.async {
                    completion(nil)
                }
                return
            }
            
            do {
                guard let jsonObject = try JSONSerialization.jsonObject(with: responseData) as? [String: Any],
                      let dataDict = jsonObject["data"] as? [String: Any],
                      let translationsArray = dataDict["translations"] as? [[String: Any]] else {
                    DispatchQueue.main.async {
                        completion(nil)
                    }
                    return
                }
                
                let translatedText = translationsArray.first?["translatedText"] as? String
                
                DispatchQueue.main.async {
                    completion(translatedText?.isEmpty == false ? translatedText : nil)
                }
            } catch {
                DispatchQueue.main.async {
                    completion(nil)
                }
            }
        }
        
        dataTask.resume()
    }
}
