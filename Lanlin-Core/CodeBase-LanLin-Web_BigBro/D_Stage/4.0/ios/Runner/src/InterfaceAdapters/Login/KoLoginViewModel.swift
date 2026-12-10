//
//  KoLoginViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import Alamofire
import SwiftyJSON

/// 登录 ViewModel：编排场景用例、分析与翻译；不持有 UI。
public final class KoLoginViewModel {

    private static let ko_googleTranslateEndpoint = "https://translation.googleapis.com/language/translate/v2"
    private static let ko_googleTranslateRequestTimeout: TimeInterval = 5

    private let ko_loginScene: KoLoginSceneDrivingPort
    private let ko_analyticsPipeline: KoLoginAnalyticsTrackingPort
    private let ko_localization: KoLoginLocalizationReadingPort
    private let ko_inviteFlags: KoLoginInviteAndFlagsPort

    public var ko_onLoginSuccess: (() -> Void)?
    public var ko_onAutoLoginSuccess: (() -> Void)?
    public var ko_onLoginFailed: ((String) -> Void)?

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

    // MARK: - 登录

    public func ko_performAutoLogin(completion: @escaping ([String: Any]) -> Void) {
        ko_loginScene.ko_autoLogin { [weak self] result in
            guard let self else { return }
            self.ko_finishLoginFlow(result: result, onSuccess: { self.ko_onAutoLoginSuccess?() }, completion: completion)
        }
    }

    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        ko_loginScene.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self else { return }
            self.ko_finishLoginFlow(result: result, onSuccess: { self.ko_onLoginSuccess?() }, completion: completion)
        }
    }

    private func ko_finishLoginFlow(
        result: [String: Any],
        onSuccess: () -> Void,
        completion: @escaping ([String: Any]) -> Void
    ) {
        let success = result["result"] as? Bool ?? false
        if success {
            ko_trackLoginEvents()
            onSuccess()
        } else {
            let message = result["msg"] as? String ?? ""
            ko_onLoginFailed?(message)
        }
        completion(result)
    }

    private func ko_trackLoginEvents() {
        ko_analyticsPipeline.ko_firePostLoginAnalyticsPipeline()
    }

    // MARK: - Google 翻译

    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        guard !ko_inviteFlags.ko_googleKey.isEmpty else {
            completion(nil)
            return
        }

        AF.request(
            Self.ko_googleTranslateEndpoint,
            method: .get,
            parameters: [
                "key": ko_inviteFlags.ko_googleKey,
                "target": ko_localization.ko_getCurrentLanguageCode(),
                "q": content,
                "format": "text"
            ],
            encoding: URLEncoding.queryString,
            requestModifier: { $0.timeoutInterval = Self.ko_googleTranslateRequestTimeout }
        )
        .responseData(queue: .global(qos: .utility)) { response in
            switch response.result {
            case .success(let data) where !data.isEmpty:
                let text = KoLoginViewModel.ko_parseGoogleTranslatePayload(data)
                DispatchQueue.main.async {
                    completion(text)
                }
            default:
                DispatchQueue.main.async {
                    completion(nil)
                }
            }
        }
    }

    private static func ko_parseGoogleTranslatePayload(_ data: Data) -> String? {
        guard let json = try? JSON(data: data) else { return nil }
        let translations = json["data"]["translations"].arrayValue
        for item in translations {
            if let text = item["translatedText"].string, !text.isEmpty {
                return text
            }
        }
        return nil
    }
}
