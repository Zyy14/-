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
        let pairs: [(String, Any)] = [
            ("pkg", KoApp.default.ko_pkg),
            ("ver", Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""),
            ("device-id", KoApp.default.ko_uuid),
            ("userId", KoApp.default.ko_userId)
        ]
        return pairs.reduce(into: [:]) { $0[$1.0] = $1.1 }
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
        switch incoming {
        case .some(let payload):
            return payload
        case .none:
            guard let stored = UserDefaults.standard.data(forKey: "af_data"),
                  let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] else {
                return nil
            }
            KoApp.default.ko_afConversion = dic
            return dic
        }
    }

    func ko_submitAppsFlyerAttributionIfActive(incoming: [String: Any]?) {
        ko_persistAppsFlyerSnapshot(incoming)
        guard KoApp.default.ko_attribution_sdk == "AF" else {
            return
        }
        guard let af = ko_resolveAppsFlyerPayload(incoming: incoming) else {
            return
        }
        let afFieldMappings: [(String, String)] = [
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
        let afPayload = afFieldMappings.reduce(into: ko_baseFields()) { result, mapping in
            result[mapping.0] = af[mapping.1] ?? ""
        }
        let p = afPayload.merging([
            "attributionSdk": "AF",
            "attributionSdkVer": AppsFlyerLib.shared().getSDKVersion()
        ]) { _, new in new }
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
        let fieldPairs: [(String, String?)] = [
            ("network", attribution.network),
            ("adgroup", attribution.adgroup),
            ("creative", attribution.creative),
            ("campaign", attribution.campaign)
        ]
        KoApp.default.ko_ajData = fieldPairs.reduce(into: [:]) { result, pair in
            result[pair.0] = Self.ko_percentEncode(pair.1 ?? "")
        }
    }

    func ko_submitAdjustAttributionIfActive(live attribution: ADJAttribution?) {
        ko_persistAdjustSnapshot(attribution)
        guard KoApp.default.ko_attribution_sdk != "AF" else {
            return
        }
        let resolved = ko_resolveAdjustAttribution(from: attribution)
        guard let adj = resolved else {
            return
        }
        let adjFieldMappings: [(String, String)] = [
            ("utmSource", Self.ko_percentEncode(adj.network ?? "")),
            ("adgroupId", Self.ko_percentEncode(adj.adgroup ?? "")),
            ("adsetId", Self.ko_percentEncode(adj.creative ?? "")),
            ("campaignId", Self.ko_percentEncode(adj.campaign ?? "")),
            ("attributionSdk", KoApp.default.ko_attribution_sdk),
            ("attributionSdkVer", Adjust.sdkVersion() ?? ""),
            ("adset", ""),
            ("afStatus", ""),
            ("agency", ""),
            ("afChannel", ""),
            ("campaign", "")
        ]
        let p = adjFieldMappings.reduce(into: ko_baseFields()) { $0[$1.0] = $1.1 }
        ko_fire(p)
    }

    /// Adjust 归因数据决策：优先 live，否则从缓存恢复并同步 Shell 字段。
    private func ko_resolveAdjustAttribution(from live: ADJAttribution?) -> ADJAttribution? {
        if let a = live { return a }
        guard let stored = UserDefaults.standard.data(forKey: "aj_data"),
              let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] else {
            return nil
        }
        let adid = dic["adid"] as? String ?? ""
        let restored = ADJAttribution.data(withJsonDict: dic, adid: adid)
        if let a = restored { ko_syncAdjustShellFields(from: a) }
        return restored
    }
}

// MARK: - 第三方 SDK 调用（Facebook / AppsFlyer / Adjust）

/// Facebook 初始化、购买与 AppsFlyer / Adjust 对应静态入口，供 `KoAnalyticsManager` 聚合调用。
final class KoAnalyticsVendorSDK {
    private init() {}

    static func ko_analyticsFacebookBootstrap() {
        let rawId = KoApp.default.ko_configFbId
        let rawToken = KoApp.default.ko_configFbToken
        let credentialsValid = !rawId.isEmpty && !rawToken.isEmpty
        let fbId = credentialsValid ? rawId : ""
        let token = credentialsValid ? rawToken : ""
        let display = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String)
            ?? (Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String)
            ?? ""
        let applySettings: [(Settings, String) -> Void] = [
            { s, _ in s.appID = fbId },
            { s, _ in s.clientToken = token },
            { s, _ in s.appURLSchemeSuffix = fbId },
            { s, _ in s.displayName = display },
            { s, _ in s.isAutoLogAppEventsEnabled = true },
            { s, _ in s.isAdvertiserIDCollectionEnabled = true }
        ]
        applySettings.forEach { $0(Settings.shared, "") }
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
        let pending = ko_pendingTokens
        ko_pendingTokens = []
        pending.forEach { Adjust.trackEvent(ADJEvent(eventToken: $0)) }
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
        let purchaseActions: [(Double, String) -> Void] = [
            KoAnalyticsVendorSDK.ko_analyticsFacebookLogPurchase,
            KoAnalyticsVendorSDK.ko_analyticsAppsFlyerLogPurchase,
            KoAnalyticsVendorSDK.ko_analyticsAdjustLogPurchase
        ]
        purchaseActions.forEach { $0(amount, currency) }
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
        ko_dispatchInviteCodeIfPresent(from: payload)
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

        ko_installAdjustLifecycleObserversIfNeeded()
        Adjust.trackSubsessionStart()
    }

    /// 邀请码广播，解耦 onConversionDataSuccess 内联逻辑。
    private func ko_dispatchInviteCodeIfPresent(from payload: [String: Any]) {
        guard let code = payload["invite_code"] as? String, !code.isEmpty else { return }
        NotificationCenter.default.post(
            name: Notification.Name(rawValue: "GetInviteCode"),
            object: nil,
            userInfo: ["code": code]
        )
    }

    /// 通知注册表驱动，避免重复注册生命周期观察者。
    private func ko_installAdjustLifecycleObserversIfNeeded() {
        guard !ko_adjustLifecycleObserversInstalled else { return }
        let lifecycleMap: [(Notification.Name, Selector)] = [
            (UIApplication.didBecomeActiveNotification, #selector(ko_adjustOnDidBecomeActive)),
            (UIApplication.willResignActiveNotification, #selector(ko_adjustOnWillResignActive))
        ]
        lifecycleMap.forEach { name, selector in
            NotificationCenter.default.addObserver(self, selector: selector, name: name, object: nil)
        }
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
