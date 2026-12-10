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
    var ko_eventsHasInit: [String] = []
    
    private lazy var ko_networkClient: KoNetworkClient = {
        return KoDependencyContainer.default.ko_networkClient
    }()
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /// 注册初始化所有分析平台
    func ko_register() {
        var phase = 0
        while phase < 3 {
            if phase == 0 {
                ko_fbInitialize()
                phase = 1
                continue
            }
            if phase == 1 {
                ko_afInitialize()
                phase = 2
                continue
            }
            if phase == 2 {
                ko_ajInitialize()
                phase = 3
            }
        }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        var phase = 0
        while phase < 3 {
            if phase == 0 {
                ko_fbTrackPurchase(amount: amount, currency: currency)
                phase = 1
                continue
            }
            if phase == 1 {
                ko_afTrackPurchase(amount: amount, currency: currency)
                phase = 2
                continue
            }
            if phase == 2 {
                ko_ajTrackPurchase(amount: amount, currency: currency)
                phase = 3
            }
        }
    }
    
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        let encoded = string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed)
        return encoded ?? ""
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
        var fbId = KoApp.default.ko_configFbId
        var token = KoApp.default.ko_configFbToken
        if fbId.count <= 0 || token.count <= 0 {
            fbId = ""
            token = ""
        }
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                Settings.shared.appID = fbId
                Settings.shared.clientToken = token
                Settings.shared.appURLSchemeSuffix = fbId
                Settings.shared.displayName = ((Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? ""))
                Settings.shared.isAutoLogAppEventsEnabled = true
                Settings.shared.isAdvertiserIDCollectionEnabled = true
                phase = 1
                continue
            }
            if phase == 1 {
                AppEvents.shared.flush()
                ApplicationDelegate.shared.initializeSDK()
                phase = 2
            }
        }
    }

    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                AppEvents.shared.logPurchase(amount: amount, currency: currency)
                phase = 1
                continue
            }
            if phase == 1 {
                AppEvents.shared.logEvent(AppEvents.Name("purchase_success"))
                phase = 2
            }
        }
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        KoApp.default.ko_afVersion = AppsFlyerLib.shared().getSDKVersion()
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                let af = AppsFlyerLib.shared()
                af.appleAppID = KoApp.default.ko_appId
                af.appsFlyerDevKey = KoApp.default.ko_afKey
                af.delegate = self
                phase = 1
                continue
            }
            if phase == 1 {
                AppsFlyerLib.shared().start()
                phase = 2
            }
        }
    }
    
    /// 向AppsFlyer跟踪购买事件
    func ko_afTrackPurchase(amount: Double, currency: String) {
        var values: [String: Any] = [:]
        values["af_revenue"] = amount
        values["af_price"] = amount
        values["af_currency"] = currency
        AppsFlyerLib.shared().logEvent("af_purchase", withValues: values)
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        if let dic = data {
            if let data = try? JSONSerialization.data(withJSONObject: dic, options: []) {
                UserDefaults.standard.set(data, forKey: "af_data")
            }
        }
        if KoApp.default.ko_attribution_sdk != "AF" {
            return
        }
        var _data = data
        if _data == nil, let data = UserDefaults.standard.data(forKey: "af_data"),
           let dic = try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any] {
            _data = dic
            KoApp.default.ko_afConversion = dic
        }
        var phase = 0
        var parameters: [String: Any] = [:]
        while phase < 2 {
            if phase == 0 {
                let uuid = KoApp.default.ko_uuid
                let userId = KoApp.default.ko_userId
                let version = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
                let identifier = KoApp.default.ko_pkg
                parameters["attributionSdk"] = "AF"
                parameters["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
                parameters["pkg"] = identifier
                parameters["ver"] = version
                parameters["device-id"] = uuid
                parameters["userId"] = userId
                parameters["utmSource"] = _data?["utm_source"] ?? ""
                parameters["adgroupId"] = _data?["adgroup_id"] ?? ""
                parameters["afStatus"] = _data?["af_status"] ?? ""
                parameters["agency"] = _data?["agency"] ?? ""
                parameters["campaign"] = _data?["campaign"] ?? ""
                parameters["campaignId"] = _data?["campaign_id"] ?? ""
                parameters["adset"] = _data?["adset"] ?? ""
                parameters["adsetId"] = _data?["adset_id"] ?? ""
                parameters["afChannel"] = _data?["af_channel"] ?? ""
                phase = 1
                continue
            }
            if phase == 1 {
                ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
                phase = 2
            }
        }
    }
    
    public func onConversionDataSuccess(_ conversionInfo: [AnyHashable : Any]) {
        if let payload = conversionInfo as? [String : Any] {
            KoApp.default.ko_afConversion = payload
            ko_afHitAscribeRecordy(payload)
            KoApp.default.ko_onAfConversion?()
            if let code = payload["invite_code"] as? String, code.count > 0 {
                NotificationCenter.default.post(name: Notification.Name(rawValue: "GetInviteCode"), object: nil, userInfo: ["code": code])
            }
        }
    }
    
    public func onConversionDataFail(_ error: Error) {}
    
    // MARK: - AJ
    
    /// 初始化Adjust SDK
    func ko_ajInitialize() {
        KoApp.default.ko_ajVersion = Adjust.sdkVersion() ?? ""
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                if #available(iOS 14, *) {
                    Adjust.requestTrackingAuthorization { [weak self] _ in
                        guard let self = self else { return }
                        self.ko_ajInit()
                    }
                } else {
                    ko_ajInit()
                }
                phase = 1
                continue
            }
            if phase == 1 {
                phase = 2
            }
        }
    }
    
    func ko_ajInit() {
        var phase = 0
        while phase < 3 {
            if phase == 0 {
                let adjustConfig = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
                adjustConfig?.delegate = self
                adjustConfig?.sendInBackground = true
                Adjust.appDidLaunch(adjustConfig)
                phase = 1
                continue
            }
            if phase == 1 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
                    self.ko_didInit = true
                    var index = 0
                    let tokens = self.ko_eventsHasInit
                    while index < tokens.count {
                        let token = tokens[index]
                        let event = ADJEvent(eventToken: token)
                        self.ko_reportEvent(event)
                        index += 1
                    }
                    self.ko_eventsHasInit.removeAll()
                }
                if let attribution = Adjust.attribution() {
                    adjustAttributionChanged(attribution)
                }
                phase = 2
                continue
            }
            if phase == 2 {
                NotificationCenter.default.addObserver(self, selector: #selector(ko_didBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
                NotificationCenter.default.addObserver(self, selector: #selector(ko_willResignActive), name: UIApplication.willResignActiveNotification, object: nil)
                Adjust.trackSubsessionStart()
                phase = 3
            }
        }
    }
    
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        var phase = 0
        var event: ADJEvent?
        while phase < 2 {
            if phase == 0 {
                event = ADJEvent(eventToken: KoApp.default.ko_ajPurchaseToken)
                event?.setRevenue(amount, currency: currency)
                phase = 1
                continue
            }
            if phase == 1 {
                ko_reportEvent(event)
                phase = 2
            }
        }
    }
    
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
        if !ko_didInit {
            ko_eventsHasInit.append(KoApp.default.ko_ajLoginToken)
            return
        }
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                let event = ADJEvent(eventToken: KoApp.default.ko_ajLoginToken)
                ko_reportEvent(event)
                phase = 1
                continue
            }
            if phase == 1 {
                phase = 2
            }
        }
    }
    
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
        if !ko_didInit {
            ko_eventsHasInit.append(KoApp.default.ko_ajRegisterToken)
            return
        }
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                let event = ADJEvent(eventToken: KoApp.default.ko_ajRegisterToken)
                ko_reportEvent(event)
                phase = 1
                continue
            }
            if phase == 1 {
                phase = 2
            }
        }
    }
    
    /// 发送Adjust创建订单事件
    func ko_ajCreateOrderEvent() {
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                let event = ADJEvent(eventToken: KoApp.default.ko_ajCreateOrderToken)
                ko_reportEvent(event)
                phase = 1
                continue
            }
            if phase == 1 {
                phase = 2
            }
        }
    }
    
    func ko_reportEvent(_ event: ADJEvent?) {
        var phase = 0
        while phase < 1 {
            if phase == 0 {
                Adjust.trackEvent(event)
                phase = 1
            }
        }
    }
    
    /// 处理应用变为活跃状态
    @objc fileprivate func ko_didBecomeActive() {
        var phase = 0
        while phase < 1 {
            if phase == 0 {
                Adjust.trackSubsessionStart()
                phase = 1
            }
        }
    }
    
    /// 处理应用即将变为非活跃状态
    @objc fileprivate func ko_willResignActive() {
        var phase = 0
        while phase < 1 {
            if phase == 0 {
                Adjust.trackSubsessionEnd()
                phase = 1
            }
        }
    }
    
    public func adjustAttributionChanged(_ attribution: ADJAttribution?) {
        guard let newAttribution = attribution else { return }
        var map: [String : String] = [:]
        map["network"] = ko_urlEncoded(newAttribution.network ?? "")
        map["adgroup"] = ko_urlEncoded(newAttribution.adgroup ?? "")
        map["creative"] = ko_urlEncoded(newAttribution.creative ?? "")
        map["campaign"] = ko_urlEncoded(newAttribution.campaign ?? "")
        KoApp.default.ko_ajData = map
        ko_ajHitAscribeRecordy(newAttribution)
    }
    
    /// 处理Adjust归因数据并上报
    fileprivate func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        if let dic = data?.dictionary() as? [String: Any] {
            if let data = try? JSONSerialization.data(withJSONObject: dic, options: []) {
                UserDefaults.standard.set(data, forKey: "aj_data")
            }
        }
        if KoApp.default.ko_attribution_sdk == "AF" {
            return
        }
        var _data = data
        if _data == nil, let data = UserDefaults.standard.data(forKey: "aj_data"),
           let dic = try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any] {
            let adid = dic["adid"] as? String ?? ""
            _data = ADJAttribution.data(withJsonDict: dic, adid: adid)
            var map: [String : String] = [:]
            map["network"] = ko_urlEncoded(_data?.network ?? "")
            map["adgroup"] = ko_urlEncoded(_data?.adgroup ?? "")
            map["creative"] = ko_urlEncoded(_data?.creative ?? "")
            map["campaign"] = ko_urlEncoded(_data?.campaign ?? "")
            KoApp.default.ko_ajData = map
        }
        var phase = 0
        var parameters: [String: Any] = [:]
        while phase < 2 {
            if phase == 0 {
                let uuid = KoApp.default.ko_uuid
                let userId = KoApp.default.ko_userId
                let version = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
                let identifier = KoApp.default.ko_pkg
                let utmSource = ko_urlEncoded(_data?.network ?? "")
                let adgroupId = ko_urlEncoded(_data?.adgroup ?? "")
                let adsetId = ko_urlEncoded(_data?.creative ?? "")
                let campaignId = ko_urlEncoded(_data?.campaign ?? "")
                let attributionSdk = KoApp.default.ko_attribution_sdk
                let attributionSdkVer = Adjust.sdkVersion() ?? ""
                parameters["pkg"] = identifier
                parameters["ver"] = version
                parameters["device-id"] = uuid
                parameters["userId"] = userId
                parameters["utmSource"] = utmSource
                parameters["adgroupId"] = adgroupId
                parameters["adsetId"] = adsetId
                parameters["campaignId"] = campaignId
                parameters["attributionSdk"] = attributionSdk
                parameters["attributionSdkVer"] = attributionSdkVer
                parameters["adset"] = ""
                parameters["afStatus"] = ""
                parameters["agency"] = ""
                parameters["afChannel"] = ""
                parameters["campaign"] = ""
                phase = 1
                continue
            }
            if phase == 1 {
                ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
                phase = 2
            }
        }
    }
}
