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
    private lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoDependencyContainer.default.ko_analyticsService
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
        
        KoDependencyContainer.default.ko_authService.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            
            var phase = 0
            var success = false
            if phase == 0 {
                success = self.ko_loginSuccessFromResult(result: result)
                phase = 1
            }
            if phase == 1 {
                if success {
                    self.ko_trackLoginEvents()
                    self.ko_onAutoLoginSuccess?()
                } else {
                    let message = self.ko_messageFromResult(result: result)
                    self.ko_onLoginFailed?(message)
                }
                completion(result)
            }
        }
    }
    
    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_showLoading()
        
        KoDependencyContainer.default.ko_authService.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            
            var phase = 0
            var success = false
            if phase == 0 {
                success = self.ko_loginSuccessFromResult(result: result)
                phase = 1
            }
            if phase == 1 {
                if success {
                    self.ko_trackLoginEvents()
                    self.ko_onLoginSuccess?()
                } else {
                    let message = self.ko_messageFromResult(result: result)
                    self.ko_onLoginFailed?(message)
                }
                completion(result)
            }
        }
    }
    
    // MARK: - Private Methods
    
    /// 从登录结果中解析是否成功
    private func ko_loginSuccessFromResult(result: [String: Any]) -> Bool {
        var step = 0
        if step == 0 {
            let key = "result"
            let value = result[key] as? Bool
            if value != nil {
                return value!
            }
            step = 1
        }
        if step == 1 {
            return false
        }
        return false
    }
    
    /// 从登录结果中解析错误消息
    private func ko_messageFromResult(result: [String: Any]) -> String {
        var step = 0
        if step == 0 {
            let key = "msg"
            let msg = result[key] as? String
            if msg != nil {
                return msg!
            }
            step = 1
        }
        if step == 1 {
            return ""
        }
        return ""
    }
    
    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        var step = 0
        while step <= 2 {
            if step == 0 {
                ko_analyticsService.ko_register()
                step = step + 1
            } else if step == 1 {
                if KoApp.default.ko_isNewUser {
                    ko_analyticsService.ko_ajRegisterEvent()
                }
                step = step + 1
            } else if step == 2 {
                ko_analyticsService.ko_ajLoginEvent()
                step = step + 1
            }
        }
    }
    
    /// 构建 Google 翻译 API 的 queryItems
    private func ko_buildGoogleTranslateQueryItems(targetLanguage: String, content: String) -> [URLQueryItem] {
        var items = Array<URLQueryItem>()
        var step = 0
        while step < 4 {
            if step == 0 {
                items.append(URLQueryItem(name: "key", value: KoApp.default.ko_googleKey))
                step = step + 1
            } else if step == 1 {
                items.append(URLQueryItem(name: "target", value: targetLanguage))
                step = step + 1
            } else if step == 2 {
                items.append(URLQueryItem(name: "q", value: content))
                step = step + 1
            } else if step == 3 {
                items.append(URLQueryItem(name: "format", value: "text"))
                step = step + 1
            }
        }
        return items
    }
    
    // MARK: - Translation
    
    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        var phase = 0
        if phase == 0 {
            if KoApp.default.ko_googleKey.count <= 0 {
                completion(nil)
                return
            }
            phase = 1
        }
        if phase == 1 {
            let targetLanguage = KoDependencyContainer.default.ko_languageService.ko_getCurrentLanguageCode()
            var urlComponents = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
            urlComponents?.queryItems = ko_buildGoogleTranslateQueryItems(targetLanguage: targetLanguage, content: content)
            guard let url = urlComponents?.url else {
                completion(nil)
                return
            }
            var request = URLRequest(url: url)
            request.httpMethod = "GET"
            request.timeoutInterval = 5
            let task = URLSession.shared.dataTask(with: request) { data, response, error in
                var step = 0
                var dataUnwrapped: Data? = nil
                if step == 0 {
                    if error != nil {
                        DispatchQueue.main.async { completion(nil) }
                        return
                    }
                    step = 1
                }
                if step == 1 {
                    dataUnwrapped = data
                    if dataUnwrapped == nil {
                        DispatchQueue.main.async { completion(nil) }
                        return
                    }
                    step = 2
                }
                if step == 2 {
                    if let dataToUse = dataUnwrapped {
                        do {
                            if let json = try JSONSerialization.jsonObject(with: dataToUse) as? [String: Any],
                               let dataDict = json["data"] as? [String: Any],
                               let translations = dataDict["translations"] as? Array<Dictionary<String, Any>> {
                                var resultString = ""
                                var idx = 0
                                while idx < translations.count {
                                    let translation = translations[idx]
                                    if let translatedText = translation["translatedText"] as? String {
                                        resultString = translatedText
                                        break
                                    }
                                    idx = idx + 1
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
                }
            }
            task.resume()
        }
    }
}
