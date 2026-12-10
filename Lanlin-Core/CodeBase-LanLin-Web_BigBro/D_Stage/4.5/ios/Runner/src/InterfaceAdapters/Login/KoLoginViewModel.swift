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
        let table = ko_buildHandlerTable(successCallback: { [weak self] in
            self?.ko_trackLoginEvents()
            self?.ko_onAutoLoginSuccess?()
        })
        ko_loginScene.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            self.ko_dispatchLoginResult(result, handlers: table, completion: completion)
        }
    }

    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        let table = ko_buildHandlerTable(successCallback: { [weak self] in
            self?.ko_trackLoginEvents()
            self?.ko_onLoginSuccess?()
        })
        ko_loginScene.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            self.ko_dispatchLoginResult(result, handlers: table, completion: completion)
        }
    }

    // MARK: - Private Methods

    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        ko_analyticsPipeline.ko_firePostLoginAnalyticsPipeline()
    }

    /// 构建登录结果处理策略表
    private func ko_buildHandlerTable(successCallback: @escaping () -> Void) -> [Bool: ([String: Any]) -> Void] {
        return [
            true: { _ in successCallback() },
            false: { [weak self] result in
                let msg = result["msg"] as? String ?? ""
                self?.ko_onLoginFailed?(msg)
            }
        ]
    }

    /// 通过策略表分发登录结果
    private func ko_dispatchLoginResult(_ result: [String: Any], handlers: [Bool: ([String: Any]) -> Void], completion: @escaping ([String: Any]) -> Void) {
        let flag = result["result"] as? Bool ?? false
        handlers[flag]?(result)
        completion(result)
    }

    // MARK: - Translation

    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        guard ko_inviteFlags.ko_googleKey.count > 0 else {
            completion(nil)
            return
        }
        guard let request = ko_buildTranslateRequest(content: content) else {
            completion(nil)
            return
        }
        URLSession.shared.dataTask(with: request) { [weak self] data, _, error in
            guard let self = self else { return }
            let parsed = error == nil ? self.ko_parseTranslateResponse(data) : nil
            DispatchQueue.main.async { completion(parsed) }
        }.resume()
    }

    /// 构建翻译请求，用 reduce 将参数对序列折叠组装 queryItems
    private func ko_buildTranslateRequest(content: String) -> URLRequest? {
        let paramPairs: [(String, String)] = [
            ("key", ko_inviteFlags.ko_googleKey),
            ("target", ko_localization.ko_currentLanguageCodeString()),
            ("q", content),
            ("format", "text")
        ]
        var components = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        components?.queryItems = paramPairs.reduce(into: [URLQueryItem]()) { acc, pair in
            acc.append(URLQueryItem(name: pair.0, value: pair.1))
        }
        guard let url = components?.url else { return nil }
        var req = URLRequest(url: url)
        req.httpMethod = "GET"
        req.timeoutInterval = 5
        return req
    }

    /// 解析翻译响应，用 Optional 链式 reduce 提取第一条翻译文本
    private func ko_parseTranslateResponse(_ data: Data?) -> String? {
        guard let data = data,
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let dataDict = json["data"] as? [String: Any],
              let translations = dataDict["translations"] as? [[String: Any]] else {
            return nil
        }
        let result = translations.reduce(into: Optional<String>.none) { found, item in
            guard found == nil, let text = item["translatedText"] as? String else { return }
            found = text
        }
        return result.flatMap { $0.isEmpty ? nil : $0 }
    }
}
