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
        ko_loginScene.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            self.ko_dispatchLoginResult(result, isAutoLogin: true, completion: completion)
        }
    }

    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_loginScene.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            self.ko_dispatchLoginResult(result, isAutoLogin: false, completion: completion)
        }
    }

    // MARK: - Private Methods

    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        ko_analyticsPipeline.ko_firePostLoginAnalyticsPipeline()
    }

    /// 登录结果分发层，统一处理成功/失败路径
    private func ko_dispatchLoginResult(_ result: [String: Any], isAutoLogin: Bool, completion: @escaping ([String: Any]) -> Void) {
        let succeeded = result["result"] as? Bool ?? false
        let phases: [(condition: Bool, action: () -> Void)] = [
            (
                succeeded,
                {
                    self.ko_trackLoginEvents()
                    isAutoLogin ? self.ko_onAutoLoginSuccess?() : self.ko_onLoginSuccess?()
                }
            ),
            (
                !succeeded,
                {
                    self.ko_onLoginFailed?(result["msg"] as? String ?? "")
                }
            )
        ]
        phases.first(where: { $0.condition })?.action()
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
        URLSession.shared.dataTask(with: request) { data, _, error in
            let translated = (error == nil && data != nil) ? KoLoginViewModel.ko_extractTranslation(from: data!) : nil
            DispatchQueue.main.async { completion(translated) }
        }.resume()
    }

    /// 构建翻译请求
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

    /// 从响应数据中提取翻译文本
    private static func ko_extractTranslation(from data: Data) -> String? {
        guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let dataDict = json["data"] as? [String: Any],
              let translations = dataDict["translations"] as? [[String: Any]] else {
            return nil
        }
        let result = translations.compactMap { $0["translatedText"] as? String }.first
        return result.flatMap { $0.isEmpty ? nil : $0 }
    }
}
