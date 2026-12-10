//
//  KoLoginViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 登录ViewModel
public class KoLoginViewModel {

    // MARK: - Properties
    private let ko_loginScene: KoLoginSceneDrivingPort
    private let ko_analyticsPipeline: KoLoginAnalyticsTrackingPort
    private let ko_localization: KoLoginLocalizationReadingPort
    private let ko_inviteFlags: KoLoginInviteAndFlagsPort

    // MARK: - Outputs
    public var ko_onLoginSuccess: (() -> Void)?
    public var ko_onAutoLoginSuccess: (() -> Void)?
    public var ko_onLoginFailed: ((String) -> Void)?

    // MARK: - Initialization
    public init(
        loginScene: KoLoginSceneDrivingPort,
        analyticsPipeline: KoLoginAnalyticsTrackingPort,
        localization: KoLoginLocalizationReadingPort,
        inviteFlags: KoLoginInviteAndFlagsPort
    ) {
        self.ko_loginScene = loginScene
        self.ko_analyticsPipeline = analyticsPipeline
        self.ko_localization = localization
        self.ko_inviteFlags = inviteFlags
    }

    // MARK: - Public Methods

    /// 自动登录
    public func ko_performAutoLogin(completion: @escaping ([String: Any]) -> Void) {
        
        let successRoute: () -> Void = { [weak self] in
            self?.ko_trackLoginEvents()
            self?.ko_onAutoLoginSuccess?()
        }
        ko_loginScene.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            self.ko_routeLoginResult(result, onSuccess: successRoute, onFailure: self.ko_onLoginFailed)
            completion(result)
        }
    }

    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        
        let successRoute: () -> Void = { [weak self] in
            self?.ko_trackLoginEvents()
            self?.ko_onLoginSuccess?()
        }
        ko_loginScene.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            self.ko_routeLoginResult(result, onSuccess: successRoute, onFailure: self.ko_onLoginFailed)
            completion(result)
        }
    }

    // MARK: - Private Methods

    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        ko_analyticsPipeline.ko_firePostLoginAnalyticsPipeline()
    }

    /// 依据结果字典将登录响应路由到成功或失败处理器
    private func ko_routeLoginResult(_ result: [String: Any], onSuccess: @escaping () -> Void, onFailure: ((String) -> Void)?) {
        let handlers: [Bool: () -> Void] = [
            true: onSuccess,
            false: { onFailure?(result["msg"] as? String ?? "") }
        ]
        let key = result["result"] as? Bool ?? false
        handlers[key]?()
    }

    // MARK: - Translation

    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        
        guard ko_inviteFlags.ko_googleKey.count > 0 else { completion(nil); return }

        guard let request = ko_buildTranslateRequest(content: content) else {
            completion(nil)
            return
        }

        URLSession.shared.dataTask(with: request) { data, _, error in
            let mainResult: (String?) -> Void = { value in DispatchQueue.main.async { completion(value) } }
            guard error == nil, let data = data else { mainResult(nil); return }
            mainResult(KoLoginViewModel.ko_parseTranslation(from: data))
        }.resume()
    }

    /// 构建 Google Translate 请求
    private func ko_buildTranslateRequest(content: String) -> URLRequest? {
        var components = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        components?.queryItems = [
            URLQueryItem(name: "key", value: ko_inviteFlags.ko_googleKey),
            URLQueryItem(name: "target", value: ko_localization.ko_currentLanguageCodeString()),
            URLQueryItem(name: "q", value: content),
            URLQueryItem(name: "format", value: "text")
        ]
        return components?.url.map { url in
            var req = URLRequest(url: url)
            req.httpMethod = "GET"
            req.timeoutInterval = 5
            return req
        }
    }

    /// 从响应数据中解析翻译文本
    private static func ko_parseTranslation(from data: Data) -> String? {
        let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
        let translations = (json?["data"] as? [String: Any])
            .flatMap { $0["translations"] as? [[String: Any]] }
        let text = translations?.compactMap { $0["translatedText"] as? String }.first
        return text.flatMap { $0.isEmpty ? nil : $0 }
    }
}
