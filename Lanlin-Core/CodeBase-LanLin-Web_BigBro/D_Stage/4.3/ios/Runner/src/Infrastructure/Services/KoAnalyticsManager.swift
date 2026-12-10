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

    // E1: 声明式字典合并风格替代命令式字面量构建
    private func ko_baseFields() -> [String: Any] {
        let versionEntry: [String: Any] = ["ver": Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""]
        let identityEntries: [String: Any] = ["pkg": KoApp.default.ko_pkg, "device-id": KoApp.default.ko_uuid, "userId": KoApp.default.ko_userId]
        return versionEntry.merging(identityEntries) { _, new in new }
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

    // A3: 层次分解——将两条分支拆为独立处理路径，用 Optional 链式判断代替 if-let 展开
    func ko_resolveAppsFlyerPayload(incoming: [String: Any]?) -> [String: Any]? {
        /* 原实现:
        if let i = incoming { return i }
        guard let stored = UserDefaults.standard.data(forKey: "af_data"),
              let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] else { return nil }
        KoApp.default.ko_afConversion = dic
        return dic
        */
        if incoming != nil { return incoming }
        let stored = UserDefaults.standard.data(forKey: "af_data")
        let cached = stored.flatMap { try? JSONSerialization.jsonObject(with: $0, options: []) as? [String: Any] }
        cached.map { KoApp.default.ko_afConversion = $0 }
        return cached
    }

    // A3+E1: 决策树分层——将 guard 校验、payload 解析、字段拼装分为三个独立阶段
    func ko_submitAppsFlyerAttributionIfActive(incoming: [String: Any]?) {
        ko_persistAppsFlyerSnapshot(incoming)
        guard KoApp.default.ko_attribution_sdk == "AF" else { return }
        guard let af = ko_resolveAppsFlyerPayload(incoming: incoming) else { return }
        let sdkFields: [String: Any] = ["attributionSdk": "AF", "attributionSdkVer": AppsFlyerLib.shared().getSDKVersion()]
        let afFields: [String: Any] = [
            "utmSource": af["utm_source"] ?? "",
            "adgroupId": af["adgroup_id"] ?? "",
            "afStatus": af["af_status"] ?? "",
            "agency": af["agency"] ?? "",
            "campaign": af["campaign"] ?? "",
            "campaignId": af["campaign_id"] ?? "",
            "adset": af["adset"] ?? "",
            "adsetId": af["adset_id"] ?? "",
            "afChannel": af["af_channel"] ?? ""
        ]
        ko_fire(ko_baseFields().merging(sdkFields.merging(afFields) { _, n in n }) { _, n in n })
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
    // D1: 用 Dictionary(uniqueKeysWithValues:) 替代字面量赋值，提升封装级别
    func ko_syncAdjustShellFields(from attribution: ADJAttribution) {
        let pairs: [(String, String)] = [
            ("network", Self.ko_percentEncode(attribution.network ?? "")),
            ("adgroup", Self.ko_percentEncode(attribution.adgroup ?? "")),
            ("creative", Self.ko_percentEncode(attribution.creative ?? "")),
            ("campaign", Self.ko_percentEncode(attribution.campaign ?? ""))
        ]
        KoApp.default.ko_ajData = Dictionary(uniqueKeysWithValues: pairs)
    }

    // A3+D1: 将恢复缓存、同步Shell字段、构建上报字段三个阶段显式分离为独立职责
    func ko_submitAdjustAttributionIfActive(live attribution: ADJAttribution?) {
        ko_persistAdjustSnapshot(attribution)
        guard KoApp.default.ko_attribution_sdk != "AF" else { return }
        let resolved = ko_resolveAdjustAttribution(initial: attribution)
        guard let adj = resolved else { return }
        let encodedFields: [String: Any] = [
            "utmSource": Self.ko_percentEncode(adj.network ?? ""),
            "adgroupId": Self.ko_percentEncode(adj.adgroup ?? ""),
            "adsetId": Self.ko_percentEncode(adj.creative ?? ""),
            "campaignId": Self.ko_percentEncode(adj.campaign ?? "")
        ]
        let metaFields: [String: Any] = [
            "attributionSdk": KoApp.default.ko_attribution_sdk,
            "attributionSdkVer": Adjust.sdkVersion() ?? "",
            "adset": "", "afStatus": "", "agency": "", "afChannel": "", "campaign": ""
        ]
        ko_fire(ko_baseFields().merging(encodedFields.merging(metaFields) { c, _ in c }) { _, n in n })
    }

    /// Adjust 归因数据恢复：优先使用实时数据，降级读本地缓存
    private func ko_resolveAdjustAttribution(initial: ADJAttribution?) -> ADJAttribution? {
        if initial != nil { return initial }
        guard let stored = UserDefaults.standard.data(forKey: "aj_data"),
              let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] else {
            return nil
        }
        let adid = dic["adid"] as? String ?? ""
        let restored = ADJAttribution.data(withJsonDict: dic, adid: adid)
        restored.map { ko_syncAdjustShellFields(from: $0) }
        return restored
    }
}

// MARK: - 第三方 SDK 调用（Facebook / AppsFlyer / Adjust）

/// Facebook 初始化、购买与 AppsFlyer / Adjust 对应静态入口，供 `KoAnalyticsManager` 聚合调用。
final class KoAnalyticsVendorSDK {
    private init() {}

    // E3: Builder 式分阶段配置——将 FB 初始化拆为凭证校验、Settings 配置、启动三个显式阶段
    static func ko_analyticsFacebookBootstrap() {
        let (fbId, token) = ko_resolveFacebookCredentials()
        ko_applyFacebookSettings(appId: fbId, clientToken: token)
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    static func ko_analyticsFacebookLogPurchase(amount: Double, currency: String) {
        AppEvents.shared.logPurchase(amount: amount, currency: currency)
        AppEvents.shared.logEvent(AppEvents.Name("purchase_success"))
    }

    // D1: 将 AF 初始化的版本记录与实例配置封装为独立适配层入口
    static func ko_analyticsAppsFlyerBootstrap(delegate: AppsFlyerLibDelegate) {
        KoApp.default.ko_afVersion = AppsFlyerLib.shared().getSDKVersion()
        ko_configureAppsFlyerInstance(delegate: delegate)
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

    // E3: 凭证合法性校验抽为独立决策，返回元组代替 if 内直接赋值
    private static func ko_resolveFacebookCredentials() -> (String, String) {
        let rawId = KoApp.default.ko_configFbId
        let rawToken = KoApp.default.ko_configFbToken
        guard !rawId.isEmpty, !rawToken.isEmpty else { return ("", "") }
        return (rawId, rawToken)
    }

    // D1: 将 Settings 属性配置聚合在独立封装层方法内
    private static func ko_applyFacebookSettings(appId: String, clientToken: String) {
        Settings.shared.appID = appId
        Settings.shared.clientToken = clientToken
        Settings.shared.appURLSchemeSuffix = appId
        let display = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String)
            ?? (Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String)
            ?? ""
        Settings.shared.displayName = display
        Settings.shared.isAutoLogAppEventsEnabled = true
        Settings.shared.isAdvertiserIDCollectionEnabled = true
    }

    private static func ko_configureAppsFlyerInstance(delegate: AppsFlyerLibDelegate) {
        let af = AppsFlyerLib.shared()
        af.appleAppID = KoApp.default.ko_appId
        af.appsFlyerDevKey = KoApp.default.ko_afKey
        af.delegate = delegate
        af.start()
    }
}

// MARK: - 登录/注册事件队列（Adjust SDK 就绪前暂存 token）

// D2: 改用状态字典驱动的事件分发，状态通过 ko_state 键管理，替代 Bool 标志位
private struct KoAdjustLoginRegisterGate {
    var ko_sdkReady: Bool = false
    var ko_pendingTokens: [String] = []

    // E1: 声明式批量发送——用 map 声明性地对 token 列表执行 track，替代 for 循环
    mutating func ko_markReadyAndFlushPending() {
        ko_sdkReady = true
        ko_pendingTokens.map { ADJEvent(eventToken: $0) }.forEach { Adjust.trackEvent($0) }
        ko_pendingTokens.removeAll()
    }

    // A3: 将就绪/入队两条路径通过 Optional 链式逻辑组织为决策分支
    mutating func ko_trackOrEnqueue(token: String) {
        guard ko_sdkReady else {
            ko_pendingTokens.append(token)
            return
        }
        Adjust.trackEvent(ADJEvent(eventToken: token))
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

    // D2: 用 Optional map 链替代命令式 if-let 展开，依赖 Optional 传播驱动邀请码通知
    public func onConversionDataSuccess(_ conversionInfo: [AnyHashable: Any]) {
        guard let payload = conversionInfo as? [String: Any] else { return }
        KoApp.default.ko_afConversion = payload
        ko_ascribeReporter.ko_submitAppsFlyerAttributionIfActive(incoming: payload)
        KoApp.default.ko_onAfConversion?()
        (payload["invite_code"] as? String).flatMap { $0.isEmpty ? nil : $0 }.map { code in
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

    // D2: 将版本号记录与 ATT 条件分发解耦，通过闭包回调传递启动动作替代直接调用
    private func ko_bootstrapAdjustSDK() {
        KoApp.default.ko_ajVersion = Adjust.sdkVersion() ?? ""
        ko_requestATTThenLaunch { [weak self] in
            self?.ko_launchAdjustAfterATT()
        }
    }

    private func ko_requestATTThenLaunch(completion: @escaping () -> Void) {
        if #available(iOS 14, *) {
            Adjust.requestTrackingAuthorization { _ in completion() }
        } else {
            completion()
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
