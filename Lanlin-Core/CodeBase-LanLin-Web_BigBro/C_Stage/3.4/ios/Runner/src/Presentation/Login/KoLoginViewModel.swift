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
    
    // MARK: - Public Methods
    
    /// 自动登录
    public func ko_performAutoLogin(completion: @escaping ([String: Any]) -> Void) {
        ko_showLoading()
        ko_authService.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            var phase = 0
            while phase < 2 {
                if phase == 0 {
                    let success = result["result"] as? Bool ?? false
                    if success {
                        self.ko_trackLoginEvents()
                        self.ko_onAutoLoginSuccess?()
                    } else {
                        let message = result["msg"] as? String ?? ""
                        self.ko_onLoginFailed?(message)
                    }
                    phase = 1
                    continue
                }
                if phase == 1 {
                    completion(result)
                    phase = 2
                }
            }
        }
    }
    
    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_showLoading()
        
        ko_authService.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            var phase = 0
            while phase < 2 {
                if phase == 0 {
                    let success = result["result"] as? Bool ?? false
                    if success {
                        self.ko_trackLoginEvents()
                        self.ko_onLoginSuccess?()
                    } else {
                        let message = result["msg"] as? String ?? ""
                        self.ko_onLoginFailed?(message)
                    }
                    phase = 1
                    continue
                }
                if phase == 1 {
                    completion(result)
                    phase = 2
                }
            }
        }
    }
    
    // MARK: - Private Methods
    
    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                ko_analyticsService.ko_register()
                if KoApp.default.ko_isNewUser {
                    ko_analyticsService.ko_ajRegisterEvent()
                }
                phase = 1
                continue
            }
            if phase == 1 {
                ko_analyticsService.ko_ajLoginEvent()
                phase = 2
            }
        }
    }
    
    // MARK: - Translation
    
    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        if KoApp.default.ko_googleKey.count <= 0 {
            completion(nil)
            return
        }
        
        let targetLanguage = ko_languageService.ko_getCurrentLanguageCode()
        var urlComponents = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                urlComponents?.queryItems = [
                    URLQueryItem(name: "key", value: KoApp.default.ko_googleKey),
                    URLQueryItem(name: "target", value: targetLanguage),
                    URLQueryItem(name: "q", value: content),
                    URLQueryItem(name: "format", value: "text")
                ]
                phase = 1
                continue
            }
            if phase == 1 {
                guard let url = urlComponents?.url else {
                    completion(nil)
                    return
                }
                var request = URLRequest(url: url)
                request.httpMethod = "GET"
                request.timeoutInterval = 5
                let task = URLSession.shared.dataTask(with: request) { data, response, error in
                    if let _ = error {
                        DispatchQueue.main.async {
                            completion(nil)
                        }
                        return
                    }
                    guard let data = data else {
                        DispatchQueue.main.async {
                            completion(nil)
                        }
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
                            DispatchQueue.main.async {
                                completion(nil)
                            }
                        }
                    } catch {
                        DispatchQueue.main.async {
                            completion(nil)
                        }
                    }
                }
                task.resume()
                phase = 2
            }
        }
    }
}
