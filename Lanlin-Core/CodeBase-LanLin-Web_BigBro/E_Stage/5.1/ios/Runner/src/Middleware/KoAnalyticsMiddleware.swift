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
        while !ko_pendingTokens.isEmpty {
            let next = ko_pendingTokens.removeFirst()
            Adjust.trackEvent(ADJEvent(eventToken: next))
        }
    }

    mutating func ko_trackOrEnqueue(token: String) {
        if ko_sdkReady {
            Adjust.trackEvent(ADJEvent(eventToken: token))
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
        guard case .analytics(let analyticsAction) = action else {
            next(action)
            return
        }
        if case .register = analyticsAction {
            ko_register()
        } else if case .trackPurchase(let amount, let currency) = analyticsAction {
            ko_trackPurchase(amount: amount, currency: currency)
        } else if case .ajLoginEvent = analyticsAction {
            ko_ajLoginEvent()
        } else if case .ajRegisterEvent = analyticsAction {
            ko_ajRegisterEvent()
        } else if case .ajCreateOrderEvent = analyticsAction {
            ko_ajCreateOrderEvent()
        } else if case .firePostLoginPipeline = analyticsAction {
            ko_register()
            if KoApp.default.ko_isNewUser {
                ko_ajRegisterEvent()
            }
            ko_ajLoginEvent()
        } else if case .trackCreateOrder = analyticsAction {
            ko_ajCreateOrderEvent()
        } else if case .logPurchase(let data) = analyticsAction {
            if let amount = data["paidAmount"] as? Double,
               let currency = data["paidCurrency"] as? String {
                ko_logPurchaseRevenue(amount: amount, currency: currency)
            }
        } else if case .attributionReceived = analyticsAction {
            next(action)
        }
    }

    // MARK: - SDK Registration

    func ko_register() {
        ko_analyticsFacebookBootstrap()
        ko_analyticsAppsFlyerBootstrap()
        ko_bootstrapAdjustSDK()
    }

    // MARK: - Purchase Tracking

    func ko_trackPurchase(amount: Double, currency: String) {
        let handlers: [(Double, String) -> Void] = [
            ko_analyticsFacebookLogPurchase,
            ko_analyticsAppsFlyerLogPurchase,
            ko_analyticsAdjustLogPurchase
        ]
        handlers.forEach { $0(amount, currency) }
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
}

// MARK: - Facebook SDK

private extension KoAnalyticsMiddleware {

    func ko_analyticsFacebookBootstrap() {
        let rawId = KoApp.default.ko_configFbId
        let rawToken = KoApp.default.ko_configFbToken
        let valid = (!rawId.isEmpty && !rawToken.isEmpty)
        let fbId = valid ? rawId : ""
        let token = valid ? rawToken : ""
        let shared = Settings.shared
        shared.appID = fbId
        shared.clientToken = token
        shared.appURLSchemeSuffix = fbId
        shared.displayName = ko_resolveBundleDisplayName()
        shared.isAutoLogAppEventsEnabled = true
        shared.isAdvertiserIDCollectionEnabled = true
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    /// Bundle display name resolver
    func ko_resolveBundleDisplayName() -> String {
        if let display = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String {
            return display
        }
        if let name = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String {
            return name
        }
        return ""
    }

    func ko_analyticsFacebookLogPurchase(amount: Double, currency: String) {
        AppEvents.shared.logPurchase(amount: amount, currency: currency)
        AppEvents.shared.logEvent(AppEvents.Name("purchase_success"))
    }
}

// MARK: - AppsFlyer SDK

private extension KoAnalyticsMiddleware {

    func ko_analyticsAppsFlyerBootstrap() {
        let lib = AppsFlyerLib.shared()
        lib.delegate = self
        lib.appsFlyerDevKey = KoApp.default.ko_afKey
        lib.appleAppID = KoApp.default.ko_appId
        lib.start()
        KoApp.default.ko_afVersion = lib.getSDKVersion()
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
        guard #available(iOS 14, *) else {
            ko_launchAdjustAfterATT()
            return
        }
        Adjust.requestTrackingAuthorization { [weak self] _ in
            self?.ko_launchAdjustAfterATT()
        }
    }

    func ko_launchAdjustAfterATT() {
        let config = ko_buildAdjustLaunchConfig()
        Adjust.appDidLaunch(config)
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            self?.ko_adjustLoginRegisterGate.ko_markReadyAndFlushPending()
        }
        if let cached = Adjust.attribution() {
            adjustAttributionChanged(cached)
        }
        ko_ensureAdjustLifecycleBinding()
        Adjust.trackSubsessionStart()
    }

    /// Build Adjust launch configuration
    func ko_buildAdjustLaunchConfig() -> ADJConfig? {
        let config = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        config?.delegate = self
        config?.sendInBackground = true
        return config
    }

    /// Install lifecycle notification observers for Adjust subsession tracking
    func ko_ensureAdjustLifecycleBinding() {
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
        var fields: [String: Any] = [:]
        fields["pkg"] = KoApp.default.ko_pkg
        fields["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        fields["device-id"] = KoApp.default.ko_uuid
        fields["userId"] = KoApp.default.ko_userId
        return fields
    }

    func ko_fire(_ parameters: [String: Any]) {
        ko_network.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in })
    }

    static func ko_percentEncode(_ string: String) -> String {
        string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
    }

    // MARK: AppsFlyer Attribution

    func ko_persistAppsFlyerSnapshot(_ data: [String: Any]?) {
        guard let dic = data else { return }
        guard let bytes = KoJSONAdapter.ko_toData(dic) else { return }
        KoStorageAdapter.ko_shared.ko_saveData(bytes, forKey: "af_data")
    }

    func ko_resolveAppsFlyerPayload(incoming: [String: Any]?) -> [String: Any]? {
        if incoming != nil { return incoming }
        guard let stored = KoStorageAdapter.ko_shared.ko_loadData(forKey: "af_data") else { return nil }
        guard let dic = KoJSONAdapter.ko_toDictFromData(stored) else { return nil }
        KoApp.default.ko_afConversion = dic
        return dic
    }

    func ko_submitAppsFlyerAttributionIfActive(incoming: [String: Any]?) {
        ko_persistAppsFlyerSnapshot(incoming)
        guard KoApp.default.ko_attribution_sdk == "AF" else { return }
        guard let af = ko_resolveAppsFlyerPayload(incoming: incoming) else { return }
        var p = ko_baseFields()
        p["attributionSdk"] = "AF"
        p["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
        let extracted = ko_extractAFAttributionFields(af)
        p.merge(extracted) { _, new in new }
        ko_fire(p)
    }

    /// Extract AppsFlyer attribution fields from conversion data
    func ko_extractAFAttributionFields(_ source: [String: Any]) -> [String: Any] {
        var result: [String: Any] = [:]
        result["utmSource"] = source["utm_source"] ?? ""
        result["adgroupId"] = source["adgroup_id"] ?? ""
        result["afStatus"] = source["af_status"] ?? ""
        result["agency"] = source["agency"] ?? ""
        result["campaign"] = source["campaign"] ?? ""
        result["campaignId"] = source["campaign_id"] ?? ""
        result["adset"] = source["adset"] ?? ""
        result["adsetId"] = source["adset_id"] ?? ""
        result["afChannel"] = source["af_channel"] ?? ""
        return result
    }

    // MARK: Adjust Attribution

    func ko_persistAdjustSnapshot(_ attribution: ADJAttribution?) {
        guard let raw = attribution?.dictionary() as? [String: Any] else { return }
        guard let bytes = KoJSONAdapter.ko_toData(raw) else { return }
        KoStorageAdapter.ko_shared.ko_saveData(bytes, forKey: "aj_data")
    }

    func ko_syncAdjustShellFields(from attribution: ADJAttribution) {
        var data: [String: String] = [:]
        data["network"] = Self.ko_percentEncode(attribution.network ?? "")
        data["adgroup"] = Self.ko_percentEncode(attribution.adgroup ?? "")
        data["creative"] = Self.ko_percentEncode(attribution.creative ?? "")
        data["campaign"] = Self.ko_percentEncode(attribution.campaign ?? "")
        KoApp.default.ko_ajData = data
    }

    func ko_submitAdjustAttributionIfActive(live attribution: ADJAttribution?) {
        ko_persistAdjustSnapshot(attribution)
        guard KoApp.default.ko_attribution_sdk != "AF" else { return }
        guard let adj = ko_resolveAdjustAttribution(attribution) else { return }
        var p = ko_baseFields()
        p["attributionSdk"] = KoApp.default.ko_attribution_sdk
        p["attributionSdkVer"] = Adjust.sdkVersion() ?? ""
        p["utmSource"] = Self.ko_percentEncode(adj.network ?? "")
        p["adgroupId"] = Self.ko_percentEncode(adj.adgroup ?? "")
        p["adsetId"] = Self.ko_percentEncode(adj.creative ?? "")
        p["campaignId"] = Self.ko_percentEncode(adj.campaign ?? "")
        p["adset"] = ""
        p["afStatus"] = ""
        p["agency"] = ""
        p["afChannel"] = ""
        p["campaign"] = ""
        ko_fire(p)
    }

    /// Resolve Adjust attribution from live value or local cache
    func ko_resolveAdjustAttribution(_ live: ADJAttribution?) -> ADJAttribution? {
        if let existing = live { return existing }
        guard let stored = KoStorageAdapter.ko_shared.ko_loadData(forKey: "aj_data") else { return nil }
        guard let dic = KoJSONAdapter.ko_toDictFromData(stored) else { return nil }
        let adid = dic["adid"] as? String ?? ""
        let restored = ADJAttribution.data(withJsonDict: dic, adid: adid)
        if let a = restored {
            ko_syncAdjustShellFields(from: a)
        }
        return restored
    }
}
