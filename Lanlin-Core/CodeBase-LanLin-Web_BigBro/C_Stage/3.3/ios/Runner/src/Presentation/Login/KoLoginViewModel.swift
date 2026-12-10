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
    
    private lazy var ko_translateRequestBuilder: KoTranslateRequestBuilder = {
        return KoTranslateRequestBuilder()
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
        
        ko_authService.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            
            self.ko_routeLoginOutcome(result, successSignal: self.ko_onAutoLoginSuccess)
            completion(result)
        }
    }
    
    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_showLoading()
        
        ko_authService.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            
            self.ko_routeLoginOutcome(result, successSignal: self.ko_onLoginSuccess)
            completion(result)
        }
    }
    
    // MARK: - Private Methods
    
    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        let tracker = ko_analyticsService
        tracker.ko_register()
        let eventActions: [(Bool, () -> Void)] = [
            (KoApp.default.ko_isNewUser, { tracker.ko_ajRegisterEvent() }),
            (true, { tracker.ko_ajLoginEvent() })
        ]
        eventActions.forEach { condition, action in
            guard condition else { return }
            action()
        }
    }
    
    /// 根据登录结果分发成功/失败信号
    private func ko_routeLoginOutcome(_ result: [String: Any], successSignal: (() -> Void)?) {
        let succeeded = (result["result"] as? Bool) ?? false
        guard succeeded else {
            let message = (result["msg"] as? String) ?? ""
            ko_onLoginFailed?(message)
            return
        }
        ko_trackLoginEvents()
        successSignal?()
    }
    
    // MARK: - Translation
    
    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        let apiKey = KoApp.default.ko_googleKey
        guard apiKey.count > 0 else {
            completion(nil)
            return
        }

        let langCode = ko_languageService.ko_getCurrentLanguageCode()
        let params: [String: String] = [
            "key": apiKey,
            "target": langCode,
            "q": content,
            "format": "text"
        ]

        guard let req = ko_translateRequestBuilder.ko_buildRequest(params) else {
            completion(nil)
            return
        }

        let task = URLSession.shared.dataTask(with: req) { data, response, error in
            let parsed: String? = {
                guard error == nil, let payload = data else { return nil }
                return KoTranslateRequestBuilder.ko_extractTranslation(payload)
            }()
            DispatchQueue.main.async {
                completion(parsed)
            }
        }
        task.resume()
    }
}

/// 翻译请求构建器，封装URL组装和响应解析
class KoTranslateRequestBuilder {

    private var ko_baseURL: String = "https://translation.googleapis.com/language/translate/v2"

    /// 根据参数字典构建URLRequest
    func ko_buildRequest(_ params: [String: String]) -> URLRequest? {
        var comps = URLComponents(string: ko_baseURL)
        comps?.queryItems = params.map { URLQueryItem(name: $0.key, value: $0.value) }
        guard let finalURL = comps?.url else { return nil }
        var req = URLRequest(url: finalURL)
        req.httpMethod = "GET"
        req.timeoutInterval = 5
        return req
    }

    /// 从响应数据中提取翻译文本
    static func ko_extractTranslation(_ data: Data) -> String? {
        guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let dataDict = json["data"] as? [String: Any],
              let translations = dataDict["translations"] as? [[String: Any]] else {
            return nil
        }
        let text = translations.compactMap { $0["translatedText"] as? String }.first
        guard let result = text, !result.isEmpty else { return nil }
        return result
    }
}
