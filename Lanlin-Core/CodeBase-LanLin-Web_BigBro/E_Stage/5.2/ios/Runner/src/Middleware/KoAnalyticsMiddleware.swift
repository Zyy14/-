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

    mutating func ko_markReadyAndFlushPending() {
        ko_sdkReady = true
        let drained = ko_pendingTokens
        ko_pendingTokens.removeAll()
        drained.forEach { Adjust.trackEvent(ADJEvent(eventToken: $0)) }
    }

    mutating func ko_trackOrEnqueue(token: String) {
        guard ko_sdkReady else {
            ko_pendingTokens.append(token)
            return
        }
        Adjust.trackEvent(ADJEvent(eventToken: token))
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
        guard case .analytics(let analyticsAction) = action else {
            next(action)
            return
        }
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
        case .trackCreateOrder:
            ko_ajCreateOrderEvent()
        case .firePostLoginPipeline:
            ko_runPostLoginPipeline()
        case .logPurchase(let data):
            let paidAmount = data["paidAmount"] as? Double
            let paidCurrency = data["paidCurrency"] as? String
            if let amount = paidAmount, let currency = paidCurrency {
                ko_logPurchaseRevenue(amount: amount, currency: currency)
            }
        case .attributionReceived:
            next(action)
        }
    }

    // 按新用户状态把登录后需要触发的埋点动作排成执行队列后依次执行
    private func ko_runPostLoginPipeline() {
        var pipeline: [() -> Void] = [self.ko_register]
        if KoApp.default.ko_isNewUser {
            pipeline.append(self.ko_ajRegisterEvent)
        }
        pipeline.append(self.ko_ajLoginEvent)
        pipeline.forEach { $0() }
    }

    // MARK: - SDK Registration

    func ko_register() {
        ko_analyticsFacebookBootstrap()
        ko_analyticsAppsFlyerBootstrap()
        ko_bootstrapAdjustSDK()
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
        let app = KoApp.default
        app.ko_afConversion = payload
        ko_submitAppsFlyerAttributionIfActive(incoming: payload)
        app.ko_onAfConversion?()
        let inviteCode = (payload["invite_code"] as? String).flatMap { $0.isEmpty ? nil : $0 }
        if let code = inviteCode {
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
}

// MARK: - Facebook SDK

private extension KoAnalyticsMiddleware {

    func ko_analyticsFacebookBootstrap() {
        let rawId = KoApp.default.ko_configFbId
        let rawToken = KoApp.default.ko_configFbToken
        let credentialsUsable = !rawId.isEmpty && !rawToken.isEmpty
        let fbId = credentialsUsable ? rawId : ""
        let token = credentialsUsable ? rawToken : ""
        let display = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String)
            ?? (Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String)
            ?? ""
        let settings = Settings.shared
        settings.appID = fbId
        settings.clientToken = token
        settings.appURLSchemeSuffix = fbId
        settings.displayName = display
        settings.isAutoLogAppEventsEnabled = true
        settings.isAdvertiserIDCollectionEnabled = true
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
        let af = AppsFlyerLib.shared()
        af.appleAppID = KoApp.default.ko_appId
        af.appsFlyerDevKey = KoApp.default.ko_afKey
        af.delegate = self
        af.start()
    }

    func ko_analyticsAppsFlyerLogPurchase(amount: Double, currency: String) {
        AppsFlyerLib.shared().logEvent(
            "af_purchase",
            withValues: ["af_revenue": amount, "af_price": amount, "af_currency": currency]
        )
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
        let deferredLaunch: () -> Void = { [weak self] in self?.ko_launchAdjustAfterATT() }
        guard #available(iOS 14, *) else {
            deferredLaunch()
            return
        }
        Adjust.requestTrackingAuthorization { _ in deferredLaunch() }
    }

    func ko_launchAdjustAfterATT() {
        let adjustConfig = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        adjustConfig?.delegate = self
        adjustConfig?.sendInBackground = true
        Adjust.appDidLaunch(adjustConfig)

        let flushWork = DispatchWorkItem { [weak self] in
            self?.ko_adjustLoginRegisterGate.ko_markReadyAndFlushPending()
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3, execute: flushWork)

        if let cached = Adjust.attribution() {
            adjustAttributionChanged(cached)
        }

        ko_installAdjustLifecycleObserversIfNeeded()
        Adjust.trackSubsessionStart()
    }

    // 仅在首次进入时挂载前后台切换观察者，避免重复注册
    func ko_installAdjustLifecycleObserversIfNeeded() {
        guard !ko_adjustLifecycleObserversInstalled else {
            return
        }
        let center = NotificationCenter.default
        let bindings: [(Selector, NSNotification.Name)] = [
            (#selector(ko_adjustOnDidBecomeActive), UIApplication.didBecomeActiveNotification),
            (#selector(ko_adjustOnWillResignActive), UIApplication.willResignActiveNotification)
        ]
        for (action, name) in bindings {
            center.addObserver(self, selector: action, name: name, object: nil)
        }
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
        if let incoming = incoming {
            return incoming
        }
        let restored = KoStorageAdapter.ko_shared.ko_loadData(forKey: "af_data")
            .flatMap { KoJSONAdapter.ko_toDictFromData($0) }
        if let restored = restored {
            KoApp.default.ko_afConversion = restored
        }
        return restored
    }

    func ko_submitAppsFlyerAttributionIfActive(incoming: [String: Any]?) {
        ko_persistAppsFlyerSnapshot(incoming)
        guard KoApp.default.ko_attribution_sdk == "AF",
              let af = ko_resolveAppsFlyerPayload(incoming: incoming) else {
            return
        }
        let pick: (String) -> Any = { af[$0] ?? "" }
        var p = ko_baseFields()
        let extras: [String: Any] = [
            "attributionSdk": "AF",
            "attributionSdkVer": AppsFlyerLib.shared().getSDKVersion(),
            "utmSource": pick("utm_source"),
            "adgroupId": pick("adgroup_id"),
            "afStatus": pick("af_status"),
            "agency": pick("agency"),
            "campaign": pick("campaign"),
            "campaignId": pick("campaign_id"),
            "adset": pick("adset"),
            "adsetId": pick("adset_id"),
            "afChannel": pick("af_channel")
        ]
        p.merge(extras) { _, latest in latest }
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
        // 实时归因缺失时从磁盘快照重建 Adjust 归因并回填壳层字段
        func ko_restoreFromDisk() -> ADJAttribution? {
            guard let stored = KoStorageAdapter.ko_shared.ko_loadData(forKey: "aj_data"),
                  let dic = KoJSONAdapter.ko_toDictFromData(stored) else {
                return nil
            }
            let adid = dic["adid"] as? String ?? ""
            let rebuilt = ADJAttribution.data(withJsonDict: dic, adid: adid)
            if let rebuilt = rebuilt {
                ko_syncAdjustShellFields(from: rebuilt)
            }
            return rebuilt
        }
        guard let adj = attribution ?? ko_restoreFromDisk() else {
            return
        }
        let enc = Self.ko_percentEncode
        var p = ko_baseFields()
        p["utmSource"] = enc(adj.network ?? "")
        p["adgroupId"] = enc(adj.adgroup ?? "")
        p["adsetId"] = enc(adj.creative ?? "")
        p["campaignId"] = enc(adj.campaign ?? "")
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
