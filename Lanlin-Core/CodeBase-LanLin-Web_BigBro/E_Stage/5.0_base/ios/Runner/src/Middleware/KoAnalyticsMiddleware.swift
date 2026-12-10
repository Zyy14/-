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
                ko_register()
                if KoApp.default.ko_isNewUser {
                    ko_ajRegisterEvent()
                }
                ko_ajLoginEvent()
            case .trackCreateOrder:
                ko_ajCreateOrderEvent()
            case .logPurchase(let data):
                if let amount = data["paidAmount"] as? Double,
                   let currency = data["paidCurrency"] as? String {
                    ko_logPurchaseRevenue(amount: amount, currency: currency)
                }
            case .attributionReceived:
                next(action)
            }
        default:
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
}

// MARK: - Facebook SDK

private extension KoAnalyticsMiddleware {

    func ko_analyticsFacebookBootstrap() {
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
        if #available(iOS 14, *) {
            Adjust.requestTrackingAuthorization { [weak self] _ in
                self?.ko_launchAdjustAfterATT()
            }
        } else {
            ko_launchAdjustAfterATT()
        }
    }

    func ko_launchAdjustAfterATT() {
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
        if let i = incoming {
            return i
        }
        guard let stored = KoStorageAdapter.ko_shared.ko_loadData(forKey: "af_data"),
              let dic = KoJSONAdapter.ko_toDictFromData(stored) else {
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
        var resolved = attribution
        if resolved == nil,
           let stored = KoStorageAdapter.ko_shared.ko_loadData(forKey: "aj_data"),
           let dic = KoJSONAdapter.ko_toDictFromData(stored) {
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
