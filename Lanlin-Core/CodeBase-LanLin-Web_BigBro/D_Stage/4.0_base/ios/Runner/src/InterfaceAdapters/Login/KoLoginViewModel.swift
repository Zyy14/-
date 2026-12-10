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
    }

    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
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
    }

    // MARK: - Private Methods

    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        ko_analyticsPipeline.ko_firePostLoginAnalyticsPipeline()
    }

    // MARK: - Translation

    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        if ko_inviteFlags.ko_googleKey.count <= 0 {
            completion(nil)
            return
        }

        let targetLanguage = ko_localization.ko_currentLanguageCodeString()

        var urlComponents = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        urlComponents?.queryItems = [
            URLQueryItem(name: "key", value: ko_inviteFlags.ko_googleKey),
            URLQueryItem(name: "target", value: targetLanguage),
            URLQueryItem(name: "q", value: content),
            URLQueryItem(name: "format", value: "text")
        ]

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
    }
}
