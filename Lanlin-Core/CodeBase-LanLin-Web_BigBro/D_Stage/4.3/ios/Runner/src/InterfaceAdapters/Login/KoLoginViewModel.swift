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

    /// 登录成功回调表：key 标识登录类型，value 为对应的 success handler
    private var ko_successHandlerMap: [String: () -> Void] = [:]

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
        ko_bindSuccessHandlers()
    }

    // MARK: - Public Methods

    /// 自动登录
    public func ko_performAutoLogin(completion: @escaping ([String: Any]) -> Void) {
        ko_loginScene.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            self.ko_dispatchLoginResult(result, type: "auto", completion: completion)
        }
    }

    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_loginScene.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            self.ko_dispatchLoginResult(result, type: "manual", completion: completion)
        }
    }

    // MARK: - Private Methods

    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        ko_analyticsPipeline.ko_firePostLoginAnalyticsPipeline()
    }

    /// 注册登录类型与成功 handler 的映射关系
    private func ko_bindSuccessHandlers() {
        ko_successHandlerMap["auto"] = { [weak self] in self?.ko_onAutoLoginSuccess?() }
        ko_successHandlerMap["manual"] = { [weak self] in self?.ko_onLoginSuccess?() }
    }

    /// 统一分发登录结果，通过回调表驱动不同类型的成功处理
    private func ko_dispatchLoginResult(_ result: [String: Any], type: String, completion: ([String: Any]) -> Void) {
        let succeeded = (result["result"] as? Bool) == true
        switch succeeded {
        case true:
            ko_trackLoginEvents()
            ko_successHandlerMap[type]?()
        case false:
            let message = result["msg"] as? String ?? ""
            ko_onLoginFailed?(message)
        }
        completion(result)
    }

    // MARK: - Translation

    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        let apiKey = ko_inviteFlags.ko_googleKey
        guard apiKey.count > 0 else { completion(nil); return }

        guard let request = ko_buildTranslateRequest(content: content, apiKey: apiKey) else {
            completion(nil)
            return
        }

        URLSession.shared.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }
            let translated = error == nil ? self.ko_extractTranslation(from: data) : nil
            DispatchQueue.main.async { completion(translated) }
        }.resume()
    }

    /// 构建 Google Translate 请求
    private func ko_buildTranslateRequest(content: String, apiKey: String) -> URLRequest? {
        let lang = ko_localization.ko_currentLanguageCodeString()
        var components = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        components?.queryItems = [
            URLQueryItem(name: "key", value: apiKey),
            URLQueryItem(name: "target", value: lang),
            URLQueryItem(name: "q", value: content),
            URLQueryItem(name: "format", value: "text")
        ]
        guard let url = components?.url else { return nil }
        var req = URLRequest(url: url)
        req.httpMethod = "GET"
        req.timeoutInterval = 5
        return req
    }

    /// 从响应 data 中声明式提取第一条翻译文本
    private func ko_extractTranslation(from data: Data?) -> String? {
        guard let data = data,
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let dataDict = json["data"] as? [String: Any],
              let translations = dataDict["translations"] as? [[String: Any]] else {
            return nil
        }
        return translations.compactMap { $0["translatedText"] as? String }.first.flatMap { $0.isEmpty ? nil : $0 }
    }
}
