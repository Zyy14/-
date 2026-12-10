//
//  KoAnalyticsManager.swift
//  Swift-Web
//
//  Created by waibao on 2025/7/17.
//

import Foundation
import FBSDKCoreKit
import FBAEMKit
import FBSDKCoreKit_Basics
import AppsFlyerLib
import Adjust

class KoAnalyticsManager: NSObject, AppsFlyerLibDelegate, AdjustDelegate {
    
    static let `default` = KoAnalyticsManager()
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /// 注册初始化所有分析平台
    /// 功能：依次初始化Facebook、AppsFlyer、Adjust分析SDK
    /// 重构检查重点：初始化顺序，错误处理，配置管理
    func ko_register() {
        ko_fbInitialize()
        ko_afInitialize()
        ko_ajInitialize()
    }
    
    /// 跟踪购买事件到所有分析平台
    /// 功能：同时向Facebook、AppsFlyer、Adjust发送购买事件
    /// 重构检查重点：数据一致性，错误处理，重复发送防范
    func ko_trackPurchase(amount: Double, currency: String) {
        ko_fbTrackPurchase(amount: amount, currency: currency)
        ko_afTrackPurchase(amount: amount, currency: currency)
        ko_ajTrackPurchase(amount: amount, currency: currency)
    }
    
    /// URL编码工具方法
    /// 功能：将字符串进行URL编码，处理特殊字符
    /// 重构检查重点：编码规则的完整性，错误处理，通用工具的抽取
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        return string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    /// 功能：配置Facebook应用ID和令牌，启用事件跟踪和广告ID收集
    /// 重构检查重点：配置参数验证，错误处理，隐私设置的合理性
    func ko_fbInitialize() {
        let fbId = KoApp.default.ko_configFbId
        let token = KoApp.default.ko_configFbToken
        guard fbId.count > 0, token.count > 0 else {
            return
        }
        Settings.shared.appID = fbId
        Settings.shared.clientToken = token
        Settings.shared.appURLSchemeSuffix = fbId
        Settings.shared.displayName = ((Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? ""))
        Settings.shared.isAutoLogAppEventsEnabled = true
        Settings.shared.isAdvertiserIDCollectionEnabled = true
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    /// 向Facebook跟踪购买事件
    /// 功能：记录购买金额和货币，发送购买成功事件
    /// 重构检查重点：事件命名的统一性，数据格式验证，重复发送防范
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        AppEvents.shared.logPurchase(amount: amount, currency: currency)
        AppEvents.shared.logEvent(AppEvents.Name("purchase_success"))
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    /// 功能：配置AppsFlyer应用ID和开发者密钥，设置代理并启动SDK
    /// 重构检查重点：配置参数管理，错误处理，代理方法实现
    func ko_afInitialize() {
        KoApp.default.ko_afVersion = AppsFlyerLib.shared().getSDKVersion()
        
        let af = AppsFlyerLib.shared()
        af.appleAppID = KoApp.default.ko_appId
        af.appsFlyerDevKey = KoApp.default.ko_afKey
        af.delegate = self
        af.start()
    }
    
    /// 向AppsFlyer跟踪购买事件
    /// 功能：发送购买事件到AppsFlyer，包含收入、价格和货币信息
    /// 重构检查重点：事件参数的标准化，数据格式验证，重复字段的合理性
    func ko_afTrackPurchase(amount: Double, currency: String) {
        AppsFlyerLib.shared().logEvent("af_purchase", withValues: ["af_revenue" : amount, "af_price" : amount, "af_currency" : currency])
    }
    
    /// 处理AppsFlyer归因数据并上报
    /// 功能：缓存AF归因数据，构建上报参数，向后端发送归因记录
    /// 重构检查重点：数据缓存策略，参数映射逻辑，错误处理，方法命名
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        if let dic = data {
            if let data = try? JSONSerialization.data(withJSONObject: dic, options: []) {
                UserDefaults.standard.set(data, forKey: "af_data")
            }
        }

        guard KoApp.default.ko_attribution_sdk == "AF" else {
            return
        }
        var _data = data
        if _data == nil, let data = UserDefaults.standard.data(forKey: "af_data"),
           let dic = try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any] {
            _data = dic
            KoApp.default.ko_afConversion = dic
        }
        
        let uuid = KoApp.default.ko_uuid
        let userId = KoApp.default.ko_userId
        let version = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
        let identifier = KoApp.default.ko_pkg
        let parameters:[String:Any] = [
            "attributionSdk": "AF",
            "attributionSdkVer": AppsFlyerLib.shared().getSDKVersion(),
            "pkg": identifier,
            "ver":  version,
            "device-id": uuid,
            "userId": userId,
            "utmSource": _data?["utm_source"] ?? "",
            "adgroupId": _data?["adgroup_id"] ?? "",
            "afStatus": _data?["af_status"] ?? "",
            "agency": _data?["agency"] ?? "",
            "campaign": _data?["campaign"] ?? "",
            "campaignId": _data?["campaign_id"] ?? "",
            "adset": _data?["adset"] ?? "",
            "adsetId": _data?["adset_id"] ?? "",
            "afChannel": _data?["af_channel"] ?? "",
        ]
        KoAPIClient.ko_post(KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
    }
    
    func onConversionDataSuccess(_ conversionInfo: [AnyHashable : Any]) {
        if let payload = conversionInfo as? [String : Any] {
            KoApp.default.ko_afConversion = payload
            ko_afHitAscribeRecordy(payload)
            KoApp.default.ko_onAfConversion?()
        }
    }
    
    func onConversionDataFail(_ error: Error) {}
    
    // MARK: - AJ
    
    /// 初始化Adjust SDK
    /// 功能：请求跟踪授权，配置Adjust参数，设置代理和通知监听
    /// 重构检查重点：授权处理流程，配置参数管理，通知监听的内存管理
    func ko_ajInitialize() {
        KoApp.default.ko_ajVersion = Adjust.sdkVersion() ?? ""
        Adjust.requestTrackingAuthorization { [weak self] status in
            guard let self = self else {
                return
            }
            
            let adjustConfig = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
            adjustConfig?.delegate = self
            adjustConfig?.sendInBackground = true
            Adjust.appDidLaunch(adjustConfig)  
            if let attribution = Adjust.attribution() {
                adjustAttributionChanged(attribution)
            }
            
            NotificationCenter.default.addObserver(self, selector: #selector(ko_didBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
            NotificationCenter.default.addObserver(self, selector: #selector(ko_willResignActive), name: UIApplication.willResignActiveNotification, object: nil)
            
            Adjust.trackSubsessionStart()
        }
    }
    
    /// 向Adjust跟踪购买事件
    /// 功能：创建购买事件，设置收入和货币，发送到Adjust
    /// 重构检查重点：事件token管理，错误处理，数据验证
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        let event = ADJEvent(eventToken: KoApp.default.ko_ajPurchaseToken)
        event?.setRevenue(amount, currency: currency)
        Adjust.trackEvent(event)
    }
    
    /// 发送Adjust登录事件
    /// 功能：延迟5秒发送登录事件到Adjust
    /// 重构检查重点：延迟时间的合理性，事件发送的统一管理
    func ko_ajLoginEvent() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) {
            let event = ADJEvent(eventToken: KoApp.default.ko_ajLoginToken)
            Adjust.trackEvent(event)
        }
    }
    
    /// 发送Adjust注册事件
    /// 功能：延迟5秒发送注册事件到Adjust
    /// 重构检查重点：延迟时间的合理性，事件发送的统一管理
    func ko_ajRegisterEvent() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) {
            let event = ADJEvent(eventToken: KoApp.default.ko_ajRegisterToken)
            Adjust.trackEvent(event)
        }
    }
    
    /// 发送Adjust创建订单事件
    /// 功能：发送创建订单事件到Adjust
    /// 重构检查重点：事件token管理，错误处理，发送时机
    func ko_ajCreateOrderEvent() {
        let event = ADJEvent(eventToken: KoApp.default.ko_ajCreateOrderToken)
        Adjust.trackEvent(event)
    }
    
    /// 处理应用变为活跃状态
    /// 功能：向Adjust发送子会话开始事件
    /// 重构检查重点：事件发送的必要性，与其他平台的协调
    @objc fileprivate func ko_didBecomeActive() {
        Adjust.trackSubsessionStart()
    }
    
    /// 处理应用即将变为非活跃状态
    /// 功能：向Adjust发送子会话结束事件
    /// 重构检查重点：事件发送的必要性，与其他平台的协调
    @objc fileprivate func ko_willResignActive() {
        Adjust.trackSubsessionEnd()
    }
    
    func adjustAttributionChanged(_ attribution: ADJAttribution?) {
        guard let newAttribution = attribution else { return }
        KoApp.default.ko_ajData = [
            "network": ko_urlEncoded(newAttribution.network ?? ""),
            "adgroup": ko_urlEncoded(newAttribution.adgroup ?? ""),
            "creative": ko_urlEncoded(newAttribution.creative ?? ""),
            "campaign": ko_urlEncoded(newAttribution.campaign ?? ""),
        ]
        ko_ajHitAscribeRecordy(newAttribution)
    }
    
    /// 处理Adjust归因数据并上报
    /// 功能：缓存AJ归因数据，构建上报参数，向后端发送归因记录
    /// 重构检查重点：数据缓存策略，参数映射逻辑，错误处理，与AF方法的重复代码
    fileprivate func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        if let dic = data?.dictionary() as? [String: Any] {
            if let data = try? JSONSerialization.data(withJSONObject: dic, options: []) {
                UserDefaults.standard.set(data, forKey: "aj_data")
            }
        }

        guard KoApp.default.ko_attribution_sdk != "AF" else {
            return
        }
        var _data = data
        if _data == nil, let data = UserDefaults.standard.data(forKey: "aj_data"),
           let dic = try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any] {
            let adid = dic["adid"] as? String ?? ""
            _data = ADJAttribution.data(withJsonDict: dic, adid: adid)
            KoApp.default.ko_ajData = [
                "network": ko_urlEncoded(_data?.network ?? ""),
                "adgroup": ko_urlEncoded(_data?.adgroup ?? ""),
                "creative": ko_urlEncoded(_data?.creative ?? ""),
                "campaign": ko_urlEncoded(_data?.campaign ?? ""),
            ]
        }
        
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
        let parameters:[String:Any] = [
            "pkg": identifier,
            "ver":  version,
            "device-id": uuid,
            "userId": userId,
            "utmSource": utmSource,
            "adgroupId": adgroupId,
            "adsetId": adsetId,
            "campaignId": campaignId,
            "attributionSdk": attributionSdk,
            "attributionSdkVer": attributionSdkVer,
            "adset": "",
            "afStatus": "",
            "agency": "",
            "afChannel": "",
            "campaign": ""]
        KoAPIClient.ko_post(KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
    }
}
