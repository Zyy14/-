//
//  KoAnalyticsManager.swift
//  Swift-Web
//
//  Created by waibao on 2025/7/17.
//
// lanlin归因类

import Foundation
import FBSDKCoreKit
import FBAEMKit
import FBSDKCoreKit_Basics
import AppsFlyerLib
import Adjust

public class KoAnalyticsManager: NSObject, AppsFlyerLibDelegate, AdjustDelegate {
    
    var ko_didInit = false
    var ko_eventsHasInit = Array<String>()
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /// 注册初始化所有分析平台
    func ko_register() {
        var step = 0
        while step < 3 {
            if step == 0 { ko_fbInitialize() }
            if step == 1 { ko_afInitialize() }
            if step == 2 { ko_ajInitialize() }
            step = step + 1
        }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        var step = 0
        while step <= 2 {
            if step == 0 { ko_fbTrackPurchase(amount: amount, currency: currency) }
            if step == 1 { ko_afTrackPurchase(amount: amount, currency: currency) }
            if step == 2 { ko_ajTrackPurchase(amount: amount, currency: currency) }
            step = step + 1
        }
    }
    
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        let encoded = string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed)
        if encoded == nil { return "" }
        return encoded ?? ""
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
        let resolved = ko_fbResolveCredentials()
        Settings.shared.appID = resolved.0
        Settings.shared.clientToken = resolved.1
        Settings.shared.appURLSchemeSuffix = resolved.0
        let displayName = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? (Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? ""
        Settings.shared.displayName = displayName
        Settings.shared.isAutoLogAppEventsEnabled = true
        Settings.shared.isAdvertiserIDCollectionEnabled = true
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }
    
    private func ko_fbResolveCredentials() -> (String, String) {
        var fbId = KoApp.default.ko_configFbId
        var token = KoApp.default.ko_configFbToken
        if fbId.count <= 0 || token.count <= 0 {
            fbId = ""
            token = ""
        }
        return (fbId, token)
    }

    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        ko_fbLogPurchaseAndEvent(amount: amount, currency: currency)
    }
    
    private func ko_fbLogPurchaseAndEvent(amount: Double, currency: String) {
        AppEvents.shared.logPurchase(amount: amount, currency: currency)
        AppEvents.shared.logEvent(AppEvents.Name("purchase_success"))
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        KoApp.default.ko_afVersion = AppsFlyerLib.shared().getSDKVersion()
        ko_afApplyConfig()
        ko_afStart()
    }
    
    private func ko_afApplyConfig() {
        let af = AppsFlyerLib.shared()
        af.appleAppID = KoApp.default.ko_appId
        af.appsFlyerDevKey = KoApp.default.ko_afKey
        af.delegate = self
    }
    
    private func ko_afStart() {
        AppsFlyerLib.shared().start()
    }
    
    /// 向AppsFlyer跟踪购买事件
    func ko_afTrackPurchase(amount: Double, currency: String) {
        var values = Dictionary<String, Any>()
        values["af_revenue"] = amount
        values["af_price"] = amount
        values["af_currency"] = currency
        AppsFlyerLib.shared().logEvent("af_purchase", withValues: values)
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        ko_afPersistDataIfNeeded(data: data)
        guard KoApp.default.ko_attribution_sdk == "AF" else { return }
        var _data = data
        if _data == nil, let stored = UserDefaults.standard.data(forKey: "af_data"),
           let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] {
            _data = dic
            KoApp.default.ko_afConversion = dic
        }
        let parameters = ko_afBuildAscribeParameters(data: _data)
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
    }
    
    private func ko_afPersistDataIfNeeded(data: [String: Any]?) {
        guard let dic = data else { return }
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dic, options: []) else { return }
        UserDefaults.standard.set(jsonData, forKey: "af_data")
    }
    
    private func ko_afBuildAscribeParameters(data: [String: Any]?) -> [String: Any] {
        var parameters = Dictionary<String, Any>()
        parameters["attributionSdk"] = "AF"
        parameters["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
        parameters["pkg"] = KoApp.default.ko_pkg
        parameters["ver"] = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        parameters["device-id"] = KoApp.default.ko_uuid
        parameters["userId"] = KoApp.default.ko_userId
        parameters["utmSource"] = data?["utm_source"] ?? ""
        parameters["adgroupId"] = data?["adgroup_id"] ?? ""
        parameters["afStatus"] = data?["af_status"] ?? ""
        parameters["agency"] = data?["agency"] ?? ""
        parameters["campaign"] = data?["campaign"] ?? ""
        parameters["campaignId"] = data?["campaign_id"] ?? ""
        parameters["adset"] = data?["adset"] ?? ""
        parameters["adsetId"] = data?["adset_id"] ?? ""
        parameters["afChannel"] = data?["af_channel"] ?? ""
        return parameters
    }
    
    public func onConversionDataSuccess(_ conversionInfo: [AnyHashable : Any]) {
        guard let payload = conversionInfo as? [String : Any] else { return }
        KoApp.default.ko_afConversion = payload
        ko_afHitAscribeRecordy(payload)
        KoApp.default.ko_onAfConversion?()
        if let code = payload["invite_code"] as? String, code.count > 0 {
            var userInfo = Dictionary<String, Any>()
            userInfo["code"] = code
            NotificationCenter.default.post(name: Notification.Name(rawValue: "GetInviteCode"), object: nil, userInfo: userInfo)
        }
    }
    
    public func onConversionDataFail(_ error: Error) {}
    
    // MARK: - AJ
    
    /// 初始化Adjust SDK
    func ko_ajInitialize() {
        KoApp.default.ko_ajVersion = Adjust.sdkVersion() ?? ""
        let useAuth = ko_ajNeedsTrackingAuth()
        if useAuth {
            Adjust.requestTrackingAuthorization { [weak self] status in
                self?.ko_ajInit()
            }
        } else {
            ko_ajInit()
        }
    }
    
    private func ko_ajNeedsTrackingAuth() -> Bool {
        if #available(iOS 14, *) { return true }
        return false
    }
    
    func ko_ajInit() {
        ko_ajLaunchWithConfig()
        ko_ajFlushPendingAndObserve()
        if let attribution = Adjust.attribution() {
            adjustAttributionChanged(attribution)
        }
        Adjust.trackSubsessionStart()
    }
    
    private func ko_ajLaunchWithConfig() {
        let adjustConfig = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        adjustConfig?.delegate = self
        adjustConfig?.sendInBackground = true
        Adjust.appDidLaunch(adjustConfig)
    }
    
    private func ko_ajFlushPendingAndObserve() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            guard let self = self else { return }
            self.ko_didInit = true
            for token in self.ko_eventsHasInit {
                let event = ADJEvent(eventToken: token)
                self.ko_reportEvent(event)
            }
            self.ko_eventsHasInit.removeAll()
        }
        NotificationCenter.default.addObserver(self, selector: #selector(ko_didBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_willResignActive), name: UIApplication.willResignActiveNotification, object: nil)
    }
    
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        let event = ADJEvent(eventToken: KoApp.default.ko_ajPurchaseToken)
        event?.setRevenue(amount, currency: currency)
        ko_reportEvent(event)
    }
    
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
        let token = KoApp.default.ko_ajLoginToken
        let ready = ko_didInit
        if !ready {
            ko_eventsHasInit.append(token)
            return
        }
        let event = ADJEvent(eventToken: token)
        ko_reportEvent(event)
    }
    
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
        let token = KoApp.default.ko_ajRegisterToken
        let ready = ko_didInit
        if !ready {
            ko_eventsHasInit.append(token)
            return
        }
        let event = ADJEvent(eventToken: token)
        ko_reportEvent(event)
    }
    
    /// 发送Adjust创建订单事件
    func ko_ajCreateOrderEvent() {
        let token = KoApp.default.ko_ajCreateOrderToken
        let event = ADJEvent(eventToken: token)
        ko_reportEvent(event)
    }
    
    func ko_reportEvent(_ event: ADJEvent?) {
        Adjust.trackEvent(event)
    }
    
    /// 处理应用变为活跃状态
    @objc fileprivate func ko_didBecomeActive() {
        let action = "start"
        if action == "start" {
            Adjust.trackSubsessionStart()
        }
    }
    
    /// 处理应用即将变为非活跃状态
    @objc fileprivate func ko_willResignActive() {
        let action = "end"
        if action == "end" {
            Adjust.trackSubsessionEnd()
        }
    }
    
    public func adjustAttributionChanged(_ attribution: ADJAttribution?) {
        guard let newAttribution = attribution else { return }
        let map = ko_ajBuildAttributionMap(attribution: newAttribution)
        KoApp.default.ko_ajData = map
        ko_ajHitAscribeRecordy(newAttribution)
    }
    
    private func ko_ajBuildAttributionMap(attribution: ADJAttribution?) -> [String: String] {
        var map = Dictionary<String, String>()
        map["network"] = ko_urlEncoded(attribution?.network ?? "")
        map["adgroup"] = ko_urlEncoded(attribution?.adgroup ?? "")
        map["creative"] = ko_urlEncoded(attribution?.creative ?? "")
        map["campaign"] = ko_urlEncoded(attribution?.campaign ?? "")
        return map
    }
    
    /// 处理Adjust归因数据并上报
    fileprivate func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        ko_ajPersistDataIfNeeded(data: data)
        guard KoApp.default.ko_attribution_sdk != "AF" else { return }
        var _data = data
        if _data == nil, let stored = UserDefaults.standard.data(forKey: "aj_data"),
           let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] {
            let adid = dic["adid"] as? String ?? ""
            _data = ADJAttribution.data(withJsonDict: dic, adid: adid)
            let map = ko_ajBuildAttributionMap(attribution: _data)
            KoApp.default.ko_ajData = map
        }
        let parameters = ko_ajBuildAscribeParameters(data: _data)
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
    }
    
    private func ko_ajPersistDataIfNeeded(data: ADJAttribution?) {
        guard let dic = data?.dictionary() as? [String: Any] else { return }
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dic, options: []) else { return }
        UserDefaults.standard.set(jsonData, forKey: "aj_data")
    }
    
    private func ko_ajBuildAscribeParameters(data: ADJAttribution?) -> [String: Any] {
        var parameters = Dictionary<String, Any>()
        parameters["pkg"] = KoApp.default.ko_pkg
        parameters["ver"] = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
        parameters["device-id"] = KoApp.default.ko_uuid
        parameters["userId"] = KoApp.default.ko_userId
        parameters["utmSource"] = ko_urlEncoded(data?.network ?? "")
        parameters["adgroupId"] = ko_urlEncoded(data?.adgroup ?? "")
        parameters["adsetId"] = ko_urlEncoded(data?.creative ?? "")
        parameters["campaignId"] = ko_urlEncoded(data?.campaign ?? "")
        parameters["attributionSdk"] = KoApp.default.ko_attribution_sdk
        parameters["attributionSdkVer"] = Adjust.sdkVersion() ?? ""
        parameters["adset"] = ""
        parameters["afStatus"] = ""
        parameters["agency"] = ""
        parameters["afChannel"] = ""
        parameters["campaign"] = ""
        return parameters
    }
}
