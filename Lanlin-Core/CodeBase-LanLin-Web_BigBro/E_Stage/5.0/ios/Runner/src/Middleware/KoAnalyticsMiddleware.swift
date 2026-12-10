import Foundation
import UIKit
import FBSDKCoreKit
import FBAEMKit
import FBSDKCoreKit_Basics
import AppsFlyerLib
import Adjust

private struct KoAdjustLoginRegisterGate {
    var ko_sdkReady: Bool = false
    var ko_pendingTokens: [String] = []

    /// 标记就绪并批量投递队列中所有待发事件
    mutating func ko_markReadyAndFlushPending() {
        ko_sdkReady = true
        ko_pendingTokens.forEach { Adjust.trackEvent(ADJEvent(eventToken: $0)) }
        ko_pendingTokens.removeAll()
    }

    /// SDK 就绪则立即发送，否则入队等待
    mutating func ko_trackOrEnqueue(token: String) {
        let ready = ko_sdkReady
        if ready {
            let fire: (String) -> Void = { Adjust.trackEvent(ADJEvent(eventToken: $0)) }
            fire(token)
        } else {
            ko_pendingTokens.append(token)
        }
    }
}

public class KoAnalyticsMiddleware: NSObject, KoMiddlewareProtocol, AppsFlyerLibDelegate, AdjustDelegate {

    private let ko_network: KoNetworkMiddleware
    private var ko_adjustLoginRegisterGate = KoAdjustLoginRegisterGate()
    private var ko_adjustLifecycleObserversInstalled = false

    init(network: KoNetworkMiddleware) {
        self.ko_network = network
        super.init()
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    // MARK: - KoMiddlewareProtocol

    func ko_handle(action: KoAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        switch action {
        case .analytics(let analyticsAction):
            switch analyticsAction {
            case .register:
                ko_register()
            case .trackPurchase(let amount, let currency):
                ko_trackPurchase(amount: amount, currency: currency)
            case .ajLoginEvent:
                ko_ajLoginEvent()
            case .ajRegisterEvent:
                ko_ajRegisterEvent()
            case .ajCreateOrderEvent:
                ko_ajCreateOrderEvent()
            case .firePostLoginPipeline:
                ko_executePostLoginPipeline()
            case .trackCreateOrder:
                ko_ajCreateOrderEvent()
            case .logPurchase(let data):
                ko_handleLogPurchaseData(data)
            case .attributionReceived:
                next(action)
            }
        default:
            next(action)
        }
    }

    // MARK: - SDK Registration

    func ko_register() {
        let steps: [() -> Void] = [
            ko_analyticsFacebookBootstrap,
            ko_analyticsAppsFlyerBootstrap,
            ko_bootstrapAdjustSDK
        ]
        steps.forEach { $0() }
    }

    // MARK: - Purchase Tracking

    func ko_trackPurchase(amount: Double, currency: String) {
        ko_analyticsFacebookLogPurchase(amount: amount, currency: currency)
        ko_analyticsAppsFlyerLogPurchase(amount: amount, currency: currency)
        ko_analyticsAdjustLogPurchase(amount: amount, currency: currency)
    }

    func ko_logPurchaseRevenue(amount: Double, currency: String) {
        ko_trackPurchase(amount: amount, currency: currency)
    }

    // MARK: - Adjust Events

    func ko_ajLoginEvent() {
        ko_adjustLoginRegisterGate.ko_trackOrEnqueue(token: KoApp.default.ko_ajLoginToken)
    }

    func ko_ajRegisterEvent() {
        ko_adjustLoginRegisterGate.ko_trackOrEnqueue(token: KoApp.default.ko_ajRegisterToken)
    }

    func ko_ajCreateOrderEvent() {
        Adjust.trackEvent(ADJEvent(eventToken: KoApp.default.ko_ajCreateOrderToken))
    }

    // MARK: - AppsFlyerLibDelegate

    public func onConversionDataSuccess(_ conversionInfo: [AnyHashable: Any]) {
        guard let payload = conversionInfo as? [String: Any] else {
            return
        }
        KoApp.default.ko_afConversion = payload
        ko_submitAppsFlyerAttributionIfActive(incoming: payload)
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

    // MARK: - AdjustDelegate

    public func adjustAttributionChanged(_ attribution: ADJAttribution?) {
        guard let newAttribution = attribution else {
            return
        }
        ko_syncAdjustShellFields(from: newAttribution)
        ko_submitAdjustAttributionIfActive(live: newAttribution)
    }

    @objc private func ko_adjustOnDidBecomeActive() {
        Adjust.trackSubsessionStart()
    }

    @objc private func ko_adjustOnWillResignActive() {
        Adjust.trackSubsessionEnd()
    }

    // MARK: - Private Helpers

    /// 登录后聚合流水线：注册SDK、条件性注册事件、登录事件
    private func ko_executePostLoginPipeline() {
        ko_register()
        if KoApp.default.ko_isNewUser {
            ko_ajRegisterEvent()
        }
        ko_ajLoginEvent()
    }

    /// 从 logPurchase data 字典中解析并触发购买
    private func ko_handleLogPurchaseData(_ data: [AnyHashable: Any]) {
        guard let amount = data["paidAmount"] as? Double,
              let currency = data["paidCurrency"] as? String else {
            return
        }
        ko_logPurchaseRevenue(amount: amount, currency: currency)
    }
}

// MARK: - Facebook SDK

private extension KoAnalyticsMiddleware {

    func ko_analyticsFacebookBootstrap() {
        ko_applyFacebookCredentials()
        ko_activateFacebookSDK()
    }

    /// 配置 Facebook AppID、Token 等凭证
    func ko_applyFacebookCredentials() {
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
    }

    /// 启用自动事件、广告标识并初始化 Facebook SDK
    func ko_activateFacebookSDK() {
        Settings.shared.isAutoLogAppEventsEnabled = true
        Settings.shared.isAdvertiserIDCollectionEnabled = true
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    func ko_analyticsFacebookLogPurchase(amount: Double, currency: String) {
        AppEvents.shared.logPurchase(amount: amount, currency: currency)
        AppEvents.shared.logEvent(AppEvents.Name("purchase_success"))
    }
}

// MARK: - AppsFlyer SDK

private extension KoAnalyticsMiddleware {

    func ko_analyticsAppsFlyerBootstrap() {
        KoApp.default.ko_afVersion = AppsFlyerLib.shared().getSDKVersion()
        ko_configureAndStartAppsFlyer(AppsFlyerLib.shared())
    }

    /// 将 appId、devKey、delegate 写入 af 实例后启动
    func ko_configureAndStartAppsFlyer(_ af: AppsFlyerLib) {
        af.appleAppID = KoApp.default.ko_appId
        af.appsFlyerDevKey = KoApp.default.ko_afKey
        af.delegate = self
        af.start()
    }

    func ko_analyticsAppsFlyerLogPurchase(amount: Double, currency: String) {
        let values: [String: Any] = ["af_revenue": amount, "af_price": amount, "af_currency": currency]
        AppsFlyerLib.shared().logEvent("af_purchase", withValues: values)
    }
}

// MARK: - Adjust SDK

private extension KoAnalyticsMiddleware {

    func ko_analyticsAdjustLogPurchase(amount: Double, currency: String) {
        let event = ADJEvent(eventToken: KoApp.default.ko_ajPurchaseToken)
        event?.setRevenue(amount, currency: currency)
        Adjust.trackEvent(event)
    }

    func ko_bootstrapAdjustSDK() {
        KoApp.default.ko_ajVersion = Adjust.sdkVersion() ?? ""
        var needsATT: Bool = false
        if #available(iOS 14, *) {
            needsATT = true
        }
        guard needsATT else {
            ko_launchAdjustAfterATT()
            return
        }
        Adjust.requestTrackingAuthorization { [weak self] _ in
            self?.ko_launchAdjustAfterATT()
        }
    }

    func ko_launchAdjustAfterATT() {
        ko_initializeAdjustConfig()
        ko_scheduleGateFlush()
        ko_restoreCachedAdjustAttribution()
        ko_installAdjustLifecycleObserversIfNeeded()
        Adjust.trackSubsessionStart()
    }

    /// 构建并启动 Adjust 配置
    func ko_initializeAdjustConfig() {
        let adjustConfig = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        adjustConfig?.delegate = self
        adjustConfig?.sendInBackground = true
        Adjust.appDidLaunch(adjustConfig)
    }

    /// 延迟 3 秒后解锁 Gate 并 flush 待发事件
    func ko_scheduleGateFlush() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            self?.ko_adjustLoginRegisterGate.ko_markReadyAndFlushPending()
        }
    }

    /// 若已有缓存归因数据则立即回调
    func ko_restoreCachedAdjustAttribution() {
        if let cached = Adjust.attribution() {
            adjustAttributionChanged(cached)
        }
    }

    /// 注册 App 前后台生命周期通知（只注册一次）
    func ko_installAdjustLifecycleObserversIfNeeded() {
        guard !ko_adjustLifecycleObserversInstalled else { return }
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
}

// MARK: - Attribution Reporting

private extension KoAnalyticsMiddleware {

    func ko_baseFields() -> [String: Any] {
        [
            "pkg": KoApp.default.ko_pkg,
            "ver": Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "",
            "device-id": KoApp.default.ko_uuid,
            "userId": KoApp.default.ko_userId
        ]
    }

    func ko_fire(_ parameters: [String: Any]) {
        ko_network.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in })
    }

    static func ko_percentEncode(_ string: String) -> String {
        string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
    }

    // MARK: AppsFlyer Attribution

    func ko_persistAppsFlyerSnapshot(_ data: [String: Any]?) {
        guard let dic = data, let bytes = KoJSONAdapter.ko_toData(dic) else {
            return
        }
        KoStorageAdapter.ko_shared.ko_saveData(bytes, forKey: "af_data")
    }

    func ko_resolveAppsFlyerPayload(incoming: [String: Any]?) -> [String: Any]? {
        guard incoming == nil else { return incoming }
        guard let stored = KoStorageAdapter.ko_shared.ko_loadData(forKey: "af_data"),
              let dic = KoJSONAdapter.ko_toDictFromData(stored) else {
            return nil
        }
        KoApp.default.ko_afConversion = dic
        return dic
    }

    func ko_submitAppsFlyerAttributionIfActive(incoming: [String: Any]?) {
        ko_persistAppsFlyerSnapshot(incoming)
        guard KoApp.default.ko_attribution_sdk == "AF",
              let af = ko_resolveAppsFlyerPayload(incoming: incoming) else {
            return
        }
        let afFieldMap: [(String, String)] = [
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
        var p = ko_baseFields()
        p["attributionSdk"] = "AF"
        p["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
        afFieldMap.forEach { p[$0.0] = af[$0.1] ?? "" }
        ko_fire(p)
    }

    // MARK: Adjust Attribution

    func ko_persistAdjustSnapshot(_ attribution: ADJAttribution?) {
        guard let dic = attribution?.dictionary() as? [String: Any],
              let bytes = KoJSONAdapter.ko_toData(dic) else {
            return
        }
        KoStorageAdapter.ko_shared.ko_saveData(bytes, forKey: "aj_data")
    }

    func ko_syncAdjustShellFields(from attribution: ADJAttribution) {
        let encoded: (String?) -> String = { Self.ko_percentEncode($0 ?? "") }
        KoApp.default.ko_ajData = [
            "network": encoded(attribution.network),
            "adgroup": encoded(attribution.adgroup),
            "creative": encoded(attribution.creative),
            "campaign": encoded(attribution.campaign)
        ]
    }

    func ko_submitAdjustAttributionIfActive(live attribution: ADJAttribution?) {
        ko_persistAdjustSnapshot(attribution)
        guard KoApp.default.ko_attribution_sdk != "AF" else { return }
        let adj = ko_resolveAdjustAttribution(attribution)
        guard let resolved = adj else { return }
        var p = ko_baseFields()
        p["utmSource"] = Self.ko_percentEncode(resolved.network ?? "")
        p["adgroupId"] = Self.ko_percentEncode(resolved.adgroup ?? "")
        p["adsetId"] = Self.ko_percentEncode(resolved.creative ?? "")
        p["campaignId"] = Self.ko_percentEncode(resolved.campaign ?? "")
        p["attributionSdk"] = KoApp.default.ko_attribution_sdk
        p["attributionSdkVer"] = Adjust.sdkVersion() ?? ""
        p["adset"] = ""
        p["afStatus"] = ""
        p["agency"] = ""
        p["afChannel"] = ""
        p["campaign"] = ""
        ko_fire(p)
    }

    /// 优先使用实时归因，缺失时从本地缓存重建
    func ko_resolveAdjustAttribution(_ live: ADJAttribution?) -> ADJAttribution? {
        if let a = live { return a }
        guard let stored = KoStorageAdapter.ko_shared.ko_loadData(forKey: "aj_data"),
              let dic = KoJSONAdapter.ko_toDictFromData(stored) else {
            return nil
        }
        let adid = dic["adid"] as? String ?? ""
        let rebuilt = ADJAttribution.data(withJsonDict: dic, adid: adid)
        if let r = rebuilt {
            ko_syncAdjustShellFields(from: r)
        }
        return rebuilt
    }
}
