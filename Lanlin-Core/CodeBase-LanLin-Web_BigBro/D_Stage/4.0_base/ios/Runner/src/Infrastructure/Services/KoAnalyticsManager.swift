//
//  KoAnalyticsManager.swift
//  Runner
//
//  多平台归因与购买上报：Facebook / AppsFlyer / Adjust。
//  分层：归因 HTTP → `KoAnalyticsAscribeReporter`；各 SDK 启动/购买 → `KoAnalyticsVendorSDK` 静态方法；
//  `KoAnalyticsManager` 仅保留门面、SDK 回调与 Adjust 冷启动编排。

import Foundation
import UIKit
import FBSDKCoreKit
import FBAEMKit
import FBSDKCoreKit_Basics
import AppsFlyerLib
import Adjust

// MARK: - 服务端归因上报（KoApp.ko_ascribeRecordReqs）

private final class KoAnalyticsAscribeReporter {

    private let ko_client: KoNetworkClient

    init(client: KoNetworkClient) {
        self.ko_client = client
    }

    private func ko_baseFields() -> [String: Any] {
        [
            "pkg": KoApp.default.ko_pkg,
            "ver": Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "",
            "device-id": KoApp.default.ko_uuid,
            "userId": KoApp.default.ko_userId
        ]
    }

    func ko_fire(_ parameters: [String: Any]) {
        ko_client.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in })
    }

    func ko_persistAppsFlyerSnapshot(_ data: [String: Any]?) {
        guard let dic = data, let bytes = try? JSONSerialization.data(withJSONObject: dic, options: []) else {
            return
        }
        UserDefaults.standard.set(bytes, forKey: "af_data")
    }

    func ko_resolveAppsFlyerPayload(incoming: [String: Any]?) -> [String: Any]? {
        if let i = incoming {
            return i
        }
        guard let stored = UserDefaults.standard.data(forKey: "af_data"),
              let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] else {
            return nil
        }
        KoApp.default.ko_afConversion = dic
        return dic
    }

    func ko_submitAppsFlyerAttributionIfActive(incoming: [String: Any]?) {
        ko_persistAppsFlyerSnapshot(incoming)
        guard KoApp.default.ko_attribution_sdk == "AF" else {
            return
        }
        guard let af = ko_resolveAppsFlyerPayload(incoming: incoming) else {
            return
        }
        var p = ko_baseFields()
        p["attributionSdk"] = "AF"
        p["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
        p["utmSource"] = af["utm_source"] ?? ""
        p["adgroupId"] = af["adgroup_id"] ?? ""
        p["afStatus"] = af["af_status"] ?? ""
        p["agency"] = af["agency"] ?? ""
        p["campaign"] = af["campaign"] ?? ""
        p["campaignId"] = af["campaign_id"] ?? ""
        p["adset"] = af["adset"] ?? ""
        p["adsetId"] = af["adset_id"] ?? ""
        p["afChannel"] = af["af_channel"] ?? ""
        ko_fire(p)
    }

    func ko_persistAdjustSnapshot(_ attribution: ADJAttribution?) {
        guard let dic = attribution?.dictionary() as? [String: Any],
              let bytes = try? JSONSerialization.data(withJSONObject: dic, options: []) else {
            return
        }
        UserDefaults.standard.set(bytes, forKey: "aj_data")
    }

    private static func ko_percentEncode(_ string: String) -> String {
        string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
    }

    /// 写入 KoApp，供 Web 注入等读取（与旧 `adjustAttributionChanged` 一致）。
    func ko_syncAdjustShellFields(from attribution: ADJAttribution) {
        KoApp.default.ko_ajData = [
            "network": Self.ko_percentEncode(attribution.network ?? ""),
            "adgroup": Self.ko_percentEncode(attribution.adgroup ?? ""),
            "creative": Self.ko_percentEncode(attribution.creative ?? ""),
            "campaign": Self.ko_percentEncode(attribution.campaign ?? "")
        ]
    }

    func ko_submitAdjustAttributionIfActive(live attribution: ADJAttribution?) {
        ko_persistAdjustSnapshot(attribution)
        guard KoApp.default.ko_attribution_sdk != "AF" else {
            return
        }
        var resolved = attribution
        if resolved == nil,
           let stored = UserDefaults.standard.data(forKey: "aj_data"),
           let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] {
            let adid = dic["adid"] as? String ?? ""
            resolved = ADJAttribution.data(withJsonDict: dic, adid: adid)
            if let a = resolved {
                ko_syncAdjustShellFields(from: a)
            }
        }
        guard let adj = resolved else {
            return
        }
        var p = ko_baseFields()
        p["utmSource"] = Self.ko_percentEncode(adj.network ?? "")
        p["adgroupId"] = Self.ko_percentEncode(adj.adgroup ?? "")
        p["adsetId"] = Self.ko_percentEncode(adj.creative ?? "")
        p["campaignId"] = Self.ko_percentEncode(adj.campaign ?? "")
        p["attributionSdk"] = KoApp.default.ko_attribution_sdk
        p["attributionSdkVer"] = Adjust.sdkVersion() ?? ""
        p["adset"] = ""
        p["afStatus"] = ""
        p["agency"] = ""
        p["afChannel"] = ""
        p["campaign"] = ""
        ko_fire(p)
    }
}

// MARK: - 第三方 SDK 调用（Facebook / AppsFlyer / Adjust）

/// Facebook 初始化、购买与 AppsFlyer / Adjust 对应静态入口，供 `KoAnalyticsManager` 聚合调用。
final class KoAnalyticsVendorSDK {
    private init() {}

    static func ko_analyticsFacebookBootstrap() {
        var fbId = KoApp.default.ko_configFbId
        var token = KoApp.default.ko_configFbToken
        if fbId.isEmpty || token.isEmpty {
            fbId = ""
            token = ""
        }
        Settings.shared.appID = fbId
        Settings.shared.clientToken = token
        Settings.shared.appURLSchemeSuffix = fbId
        let display = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String)
            ?? (Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String)
            ?? ""
        Settings.shared.displayName = display
        Settings.shared.isAutoLogAppEventsEnabled = true
        Settings.shared.isAdvertiserIDCollectionEnabled = true
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    static func ko_analyticsFacebookLogPurchase(amount: Double, currency: String) {
        AppEvents.shared.logPurchase(amount: amount, currency: currency)
        AppEvents.shared.logEvent(AppEvents.Name("purchase_success"))
    }

    static func ko_analyticsAppsFlyerBootstrap(delegate: AppsFlyerLibDelegate) {
        KoApp.default.ko_afVersion = AppsFlyerLib.shared().getSDKVersion()
        let af = AppsFlyerLib.shared()
        af.appleAppID = KoApp.default.ko_appId
        af.appsFlyerDevKey = KoApp.default.ko_afKey
        af.delegate = delegate
        af.start()
    }

    static func ko_analyticsAppsFlyerLogPurchase(amount: Double, currency: String) {
        AppsFlyerLib.shared().logEvent(
            "af_purchase",
            withValues: ["af_revenue": amount, "af_price": amount, "af_currency": currency]
        )
    }

    static func ko_analyticsAdjustLogPurchase(amount: Double, currency: String) {
        let event = ADJEvent(eventToken: KoApp.default.ko_ajPurchaseToken)
        event?.setRevenue(amount, currency: currency)
        Adjust.trackEvent(event)
    }

    static func ko_analyticsAdjustTrackCreateOrder() {
        Adjust.trackEvent(ADJEvent(eventToken: KoApp.default.ko_ajCreateOrderToken))
    }
}

// MARK: - 登录/注册事件队列（Adjust SDK 就绪前暂存 token）

private struct KoAdjustLoginRegisterGate {
    var ko_sdkReady: Bool = false
    var ko_pendingTokens: [String] = []

    mutating func ko_markReadyAndFlushPending() {
        ko_sdkReady = true
        for token in ko_pendingTokens {
            Adjust.trackEvent(ADJEvent(eventToken: token))
        }
        ko_pendingTokens.removeAll()
    }

    mutating func ko_trackOrEnqueue(token: String) {
        if ko_sdkReady {
            Adjust.trackEvent(ADJEvent(eventToken: token))
        } else {
            ko_pendingTokens.append(token)
        }
    }
}

// MARK: - Facade

public class KoAnalyticsManager: NSObject, AppsFlyerLibDelegate, AdjustDelegate {

    private let ko_ascribeReporter: KoAnalyticsAscribeReporter
    private var ko_adjustLoginRegisterGate = KoAdjustLoginRegisterGate()

    /// 避免 `ko_register()` 多次调用时重复注册 `UIApplication` 前后台通知观察者。
    private var ko_adjustLifecycleObserversInstalled = false

    private let ko_networkClient: KoNetworkClient

    public init(networkClient: KoNetworkClient) {
        self.ko_networkClient = networkClient
        self.ko_ascribeReporter = KoAnalyticsAscribeReporter(client: networkClient)
        super.init()
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    func ko_register() {
        KoAnalyticsVendorSDK.ko_analyticsFacebookBootstrap()
        KoAnalyticsVendorSDK.ko_analyticsAppsFlyerBootstrap(delegate: self)
        ko_bootstrapAdjustSDK()
    }

    func ko_trackPurchase(amount: Double, currency: String) {
        KoAnalyticsVendorSDK.ko_analyticsFacebookLogPurchase(amount: amount, currency: currency)
        KoAnalyticsVendorSDK.ko_analyticsAppsFlyerLogPurchase(amount: amount, currency: currency)
        KoAnalyticsVendorSDK.ko_analyticsAdjustLogPurchase(amount: amount, currency: currency)
    }

    func ko_ajLoginEvent() {
        ko_adjustLoginRegisterGate.ko_trackOrEnqueue(token: KoApp.default.ko_ajLoginToken)
    }

    func ko_ajRegisterEvent() {
        ko_adjustLoginRegisterGate.ko_trackOrEnqueue(token: KoApp.default.ko_ajRegisterToken)
    }

    func ko_ajCreateOrderEvent() {
        KoAnalyticsVendorSDK.ko_analyticsAdjustTrackCreateOrder()
    }

    // MARK: AppsFlyerLibDelegate

    public func onConversionDataSuccess(_ conversionInfo: [AnyHashable: Any]) {
        guard let payload = conversionInfo as? [String: Any] else {
            return
        }
        KoApp.default.ko_afConversion = payload
        ko_ascribeReporter.ko_submitAppsFlyerAttributionIfActive(incoming: payload)
        KoApp.default.ko_onAfConversion?()
        if let code = payload["invite_code"] as? String, !code.isEmpty {
            NotificationCenter.default.post(
                name: Notification.Name(rawValue: "GetInviteCode"),
                object: nil,
                userInfo: ["code": code]
            )
        }
    }

    public func onConversionDataFail(_ error: Error) {}

    // MARK: AdjustDelegate

    public func adjustAttributionChanged(_ attribution: ADJAttribution?) {
        guard let newAttribution = attribution else {
            return
        }
        ko_ascribeReporter.ko_syncAdjustShellFields(from: newAttribution)
        ko_ascribeReporter.ko_submitAdjustAttributionIfActive(live: newAttribution)
    }

    @objc fileprivate func ko_adjustOnDidBecomeActive() {
        Adjust.trackSubsessionStart()
    }

    @objc fileprivate func ko_adjustOnWillResignActive() {
        Adjust.trackSubsessionEnd()
    }

    // MARK: Adjust 冷启动（顺序与旧 `ko_ajInit` 对齐）

    private func ko_bootstrapAdjustSDK() {
        KoApp.default.ko_ajVersion = Adjust.sdkVersion() ?? ""
        if #available(iOS 14, *) {
            Adjust.requestTrackingAuthorization { [weak self] _ in
                self?.ko_launchAdjustAfterATT()
            }
        } else {
            ko_launchAdjustAfterATT()
        }
    }

    private func ko_launchAdjustAfterATT() {
        let adjustConfig = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        adjustConfig?.delegate = self
        adjustConfig?.sendInBackground = true
        Adjust.appDidLaunch(adjustConfig)

        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            self?.ko_adjustLoginRegisterGate.ko_markReadyAndFlushPending()
        }

        if let cached = Adjust.attribution() {
            adjustAttributionChanged(cached)
        }

        if !ko_adjustLifecycleObserversInstalled {
            NotificationCenter.default.addObserver(
                self,
                selector: #selector(ko_adjustOnDidBecomeActive),
                name: UIApplication.didBecomeActiveNotification,
                object: nil
            )
            NotificationCenter.default.addObserver(
                self,
                selector: #selector(ko_adjustOnWillResignActive),
                name: UIApplication.willResignActiveNotification,
                object: nil
            )
            ko_adjustLifecycleObserversInstalled = true
        }
        Adjust.trackSubsessionStart()
    }
}

// MARK: - Hexagon 端口

extension KoAnalyticsManager: KoLoginAnalyticsTrackingPort {
    public func ko_firePostLoginAnalyticsPipeline() {
        ko_register()
        if KoApp.default.ko_isNewUser {
            ko_ajRegisterEvent()
        }
        ko_ajLoginEvent()
    }
}

extension KoAnalyticsManager: KoAnalyticsPurchaseLoggingPort {
    public func ko_logPurchaseRevenue(amount: Double, currency: String) {
        ko_trackPurchase(amount: amount, currency: currency)
    }
}

extension KoAnalyticsManager: KoWebAnalyticsCreateOrderTrackingPort {
    public func ko_trackCreateOrderCreation() {
        ko_ajCreateOrderEvent()
    }
}
