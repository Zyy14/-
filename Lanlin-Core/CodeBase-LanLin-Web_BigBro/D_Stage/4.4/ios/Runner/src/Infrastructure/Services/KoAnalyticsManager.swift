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
        var result: [String: Any] = [:]
        let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        result["pkg"] = KoApp.default.ko_pkg
        result["ver"] = version
        result["device-id"] = KoApp.default.ko_uuid
        result["userId"] = KoApp.default.ko_userId
        return result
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
        
        let ctx = ko_buildAfAttributionContext(from: af)
        ko_fire(ctx)
    }

    private func ko_buildAfAttributionContext(from af: [String: Any]) -> [String: Any] {
        var p = ko_baseFields()
        let afMapping: [(String, String)] = [
            ("attributionSdk", "AF"),
            ("attributionSdkVer", AppsFlyerLib.shared().getSDKVersion())
        ]
        afMapping.forEach { p[$0.0] = $0.1 }
        let fieldMapping: [(String, String)] = [
            ("utmSource", "utm_source"),
            ("adgroupId", "adgroup_id"),
            ("afStatus", "af_status"),
            ("agency", "agency"),
            ("campaign", "campaign"),
            ("campaignId", "campaign_id"),
            ("adset", "adset"),
            ("adsetId", "adset_id"),
            ("afChannel", "af_channel")
        ]
        fieldMapping.forEach { p[$0.0] = af[$0.1] ?? "" }
        return p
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
        let keys = ["network", "adgroup", "creative", "campaign"]
        let values = [attribution.network, attribution.adgroup, attribution.creative, attribution.campaign]
        let encoded = values.map { Self.ko_percentEncode($0 ?? "") }
        KoApp.default.ko_ajData = Dictionary(uniqueKeysWithValues: zip(keys, encoded))
    }

    func ko_submitAdjustAttributionIfActive(live attribution: ADJAttribution?) {
        ko_persistAdjustSnapshot(attribution)
        guard KoApp.default.ko_attribution_sdk != "AF" else {
            return
        }
        
        let resolved = ko_resolveAdjustAttribution(live: attribution)
        guard let adj = resolved else {
            return
        }
        let payload = ko_buildAdjustPayload(from: adj)
        ko_fire(payload)
    }

    private func ko_resolveAdjustAttribution(live attribution: ADJAttribution?) -> ADJAttribution? {
        if let a = attribution { return a }
        guard let stored = UserDefaults.standard.data(forKey: "aj_data"),
              let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] else {
            return nil
        }
        let adid = dic["adid"] as? String ?? ""
        let recovered = ADJAttribution.data(withJsonDict: dic, adid: adid)
        if let r = recovered {
            ko_syncAdjustShellFields(from: r)
        }
        return recovered
    }

    private func ko_buildAdjustPayload(from adj: ADJAttribution) -> [String: Any] {
        var p = ko_baseFields()
        let dynamicPairs: [(String, String)] = [
            ("utmSource", Self.ko_percentEncode(adj.network ?? "")),
            ("adgroupId", Self.ko_percentEncode(adj.adgroup ?? "")),
            ("adsetId", Self.ko_percentEncode(adj.creative ?? "")),
            ("campaignId", Self.ko_percentEncode(adj.campaign ?? "")),
            ("attributionSdk", KoApp.default.ko_attribution_sdk),
            ("attributionSdkVer", Adjust.sdkVersion() ?? "")
        ]
        dynamicPairs.forEach { p[$0.0] = $0.1 }
        let emptyKeys = ["adset", "afStatus", "agency", "afChannel", "campaign"]
        emptyKeys.forEach { p[$0] = "" }
        return p
    }
}

// MARK: - 第三方 SDK 调用（Facebook / AppsFlyer / Adjust）

/// Facebook 初始化、购买与 AppsFlyer / Adjust 对应静态入口，供 `KoAnalyticsManager` 聚合调用。
final class KoAnalyticsVendorSDK {
    private init() {}

    static func ko_analyticsFacebookBootstrap() {
        
        let fbId = KoApp.default.ko_configFbId
        let fbToken = KoApp.default.ko_configFbToken
        let validId = (fbId.isEmpty || fbToken.isEmpty) ? "" : fbId
        let validToken = (fbId.isEmpty || fbToken.isEmpty) ? "" : fbToken
        let display = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String)
            ?? (Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String)
            ?? ""
        ko_applyFacebookSettings(appId: validId, token: validToken, display: display)
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    private static func ko_applyFacebookSettings(appId: String, token: String, display: String) {
        let settings = Settings.shared
        settings.appID = appId
        settings.clientToken = token
        settings.appURLSchemeSuffix = appId
        settings.displayName = display
        settings.isAutoLogAppEventsEnabled = true
        settings.isAdvertiserIDCollectionEnabled = true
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
        let pending = ko_pendingTokens
        ko_pendingTokens.removeAll()
        pending.map { ADJEvent(eventToken: $0) }.forEach { Adjust.trackEvent($0) }
    }

    mutating func ko_trackOrEnqueue(token: String) {
        switch ko_sdkReady {
        case true:
            Adjust.trackEvent(ADJEvent(eventToken: token))
        case false:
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
        
        let reporters: [(Double, String) -> Void] = [
            KoAnalyticsVendorSDK.ko_analyticsFacebookLogPurchase,
            KoAnalyticsVendorSDK.ko_analyticsAppsFlyerLogPurchase,
            KoAnalyticsVendorSDK.ko_analyticsAdjustLogPurchase
        ]
        reporters.forEach { $0(amount, currency) }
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
        
        ko_launchAdjustWithConfig()
        ko_scheduleGateFlush()
        ko_applyCachedAttributionIfPresent()
        ko_installLifecycleObserversIfNeeded()
        Adjust.trackSubsessionStart()
    }

    private func ko_launchAdjustWithConfig() {
        let adjustConfig = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        adjustConfig?.delegate = self
        adjustConfig?.sendInBackground = true
        Adjust.appDidLaunch(adjustConfig)
    }

    private func ko_scheduleGateFlush() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            self?.ko_adjustLoginRegisterGate.ko_markReadyAndFlushPending()
        }
    }

    private func ko_applyCachedAttributionIfPresent() {
        guard let cached = Adjust.attribution() else { return }
        adjustAttributionChanged(cached)
    }

    private func ko_installLifecycleObserversIfNeeded() {
        guard !ko_adjustLifecycleObserversInstalled else { return }
        let center = NotificationCenter.default
        let pairs: [(Selector, NSNotification.Name)] = [
            (#selector(ko_adjustOnDidBecomeActive), UIApplication.didBecomeActiveNotification),
            (#selector(ko_adjustOnWillResignActive), UIApplication.willResignActiveNotification)
        ]
        pairs.forEach { center.addObserver(self, selector: $0.0, name: $0.1, object: nil) }
        ko_adjustLifecycleObserversInstalled = true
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
