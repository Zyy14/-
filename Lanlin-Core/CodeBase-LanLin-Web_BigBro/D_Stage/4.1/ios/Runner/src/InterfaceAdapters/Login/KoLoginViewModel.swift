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
        /* 原实现保留：
        ko_loginScene.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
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
        let ctx: [String: Any] = ["mode": "auto"]
        ko_loginScene.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            self.ko_dispatchLoginResult(result, context: ctx, completion: completion)
        }
    }

    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        /* 原实现保留：
        ko_loginScene.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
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
        let ctx: [String: Any] = ["mode": "manual"]
        ko_loginScene.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            self.ko_dispatchLoginResult(result, context: ctx, completion: completion)
        }
    }

    // MARK: - Private Methods

    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        ko_analyticsPipeline.ko_firePostLoginAnalyticsPipeline()
    }

    /// 策略分发登录结果，根据 context 中 mode 决定成功回调
    private func ko_dispatchLoginResult(_ result: [String: Any], context: [String: Any], completion: @escaping ([String: Any]) -> Void) {
        let successCallbackTable: [String: () -> Void] = [
            "auto": { [weak self] in self?.ko_onAutoLoginSuccess?() },
            "manual": { [weak self] in self?.ko_onLoginSuccess?() }
        ]
        let mode = context["mode"] as? String ?? "manual"
        let succeeded = result["result"] as? Bool ?? false
        switch succeeded {
        case true:
            ko_trackLoginEvents()
            successCallbackTable[mode]?()
        case false:
            let message = result["msg"] as? String ?? ""
            ko_onLoginFailed?(message)
        }
        completion(result)
    }

    // MARK: - Translation

    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        /* 原实现保留：
        if ko_inviteFlags.ko_googleKey.count <= 0 { completion(nil); return }
        let targetLanguage = ko_localization.ko_currentLanguageCodeString()
        var urlComponents = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        urlComponents?.queryItems = [...]
        guard let url = urlComponents?.url else { completion(nil); return }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 5
        let task = URLSession.shared.dataTask(with: request) { data, response, error in ... }
        task.resume()
        */
        guard !ko_inviteFlags.ko_googleKey.isEmpty else {
            completion(nil)
            return
        }
        guard let request = ko_buildTranslateRequest(content: content) else {
            completion(nil)
            return
        }
        URLSession.shared.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }
            let translated = error == nil ? self.ko_parseTranslateResponse(data) : nil
            DispatchQueue.main.async { completion(translated) }
        }.resume()
    }

    /// 构建 Google Translate 请求
    private func ko_buildTranslateRequest(content: String) -> URLRequest? {
        var urlComponents = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        urlComponents?.queryItems = [
            URLQueryItem(name: "key", value: ko_inviteFlags.ko_googleKey),
            URLQueryItem(name: "target", value: ko_localization.ko_currentLanguageCodeString()),
            URLQueryItem(name: "q", value: content),
            URLQueryItem(name: "format", value: "text")
        ]
        guard let url = urlComponents?.url else { return nil }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 5
        return request
    }

    /// 解析 Google Translate 响应数据，提取翻译结果
    private func ko_parseTranslateResponse(_ data: Data?) -> String? {
        guard let data = data,
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let dataDict = json["data"] as? [String: Any],
              let translations = dataDict["translations"] as? [[String: Any]] else {
            return nil
        }
        let first = translations.first.flatMap { $0["translatedText"] as? String }
        return first.flatMap { $0.isEmpty ? nil : $0 }
    }
}
