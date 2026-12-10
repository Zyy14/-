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
        let platforms: [(String, () -> Void)] = [
            ("Facebook", { [weak self] in self?.ko_fbInitialize() }),
            ("AppsFlyer", { [weak self] in self?.ko_afInitialize() }),
            ("Adjust", { [weak self] in self?.ko_ajInitialize() })
        ]
        
        for platform in platforms {
            let initFunc = platform.1
            initFunc()
        }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        var trackers: [() -> Void] = []
        trackers.append({ [weak self] in self?.ko_fbTrackPurchase(amount: amount, currency: currency) })
        trackers.append({ [weak self] in self?.ko_afTrackPurchase(amount: amount, currency: currency) })
        trackers.append({ [weak self] in self?.ko_ajTrackPurchase(amount: amount, currency: currency) })
        
        var index = 0
        while index < trackers.count {
            let tracker = trackers[index]
            tracker()
            index += 1
        }
    }
    
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        let encoder: (String, CharacterSet) -> String? = { input, charset in
            return input.addingPercentEncoding(withAllowedCharacters: charset)
        }
        
        let allowedSet = CharacterSet.urlQueryAllowed
        let encoded = encoder(string, allowedSet)
        
        var state = 0
        var output = ""
        
        while state < 2 {
            switch state {
            case 0:
                if encoded != nil {
                    output = encoded!
                    state = 2
                } else {
                    state = 1
                }
            case 1:
                output = ""
                state = 2
            default:
                break
            }
        }
        
        return output
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
        var fbIdentifier = KoApp.default.ko_configFbId
        var fbToken = KoApp.default.ko_configFbToken
        
        let idLength = fbIdentifier.count
        let tokenLength = fbToken.count
        var isValid = true
        if idLength <= 0 {
            isValid = false
        }
        if tokenLength <= 0 {
            isValid = false
        }
        
        if !isValid {
            fbIdentifier = ""
            fbToken = ""
        }
        
        let settings = Settings.shared
        settings.appID = fbIdentifier
        settings.clientToken = fbToken
        settings.appURLSchemeSuffix = fbIdentifier
        
        let mainBundle = Bundle.main
        var displayNameValue: String = ""
        if let name1 = mainBundle.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String {
            displayNameValue = name1
        } else if let name2 = mainBundle.object(forInfoDictionaryKey: "CFBundleName") as? String {
            displayNameValue = name2
        }
        settings.displayName = displayNameValue
        
        settings.isAutoLogAppEventsEnabled = true
        settings.isAdvertiserIDCollectionEnabled = true
        
        let events = AppEvents.shared
        events.flush()
        
        let delegate = ApplicationDelegate.shared
        delegate.initializeSDK()
    }

    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        let operations: [(String, (AppEvents) -> Void)] = [
            ("logPurchase", { events in
                events.logPurchase(amount: amount, currency: currency)
            }),
            ("logEvent", { events in
                let name = AppEvents.Name("purchase_success")
                events.logEvent(name)
            })
        ]
        
        let eventsManager = AppEvents.shared
        var opIndex = 0
        while opIndex < operations.count {
            let operation = operations[opIndex]
            let action = operation.1
            action(eventsManager)
            opIndex += 1
        }
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        let afLib = AppsFlyerLib.shared()
        let versionString = afLib.getSDKVersion()
        KoApp.default.ko_afVersion = versionString
        
        let appInstance = KoApp.default
        let appleId = appInstance.ko_appId
        let devKey = appInstance.ko_afKey
        
        afLib.appleAppID = appleId
        afLib.appsFlyerDevKey = devKey
        afLib.delegate = self
        afLib.start()
    }
    
    /// 向AppsFlyer跟踪购买事件
    func ko_afTrackPurchase(amount: Double, currency: String) {
        let eventName = "af_purchase"
        
        let valueBuilders: [(String, Any)] = [
            ("af_revenue", amount),
            ("af_price", amount),
            ("af_currency", currency)
        ]
        
        var eventData: [String: Any] = [:]
        var builderIdx = 0
        while builderIdx < valueBuilders.count {
            let builder = valueBuilders[builderIdx]
            eventData[builder.0] = builder.1
            builderIdx += 1
        }
        
        let afLib = AppsFlyerLib.shared()
        afLib.logEvent(eventName, withValues: eventData)
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        if data != nil {
            let dic = data!
            do {
                let jsonData = try JSONSerialization.data(withJSONObject: dic, options: [])
                let defaults = UserDefaults.standard
                defaults.set(jsonData, forKey: "af_data")
            } catch {
                // Ignore serialization error
            }
        }

        let appInstance = KoApp.default
        let attributionSDK = appInstance.ko_attribution_sdk
        if attributionSDK != "AF" {
            return
        }
        
        var workingData = data
        if workingData == nil {
            let defaults = UserDefaults.standard
            if let cachedData = defaults.data(forKey: "af_data") {
                do {
                    if let dic = try JSONSerialization.jsonObject(with: cachedData, options: []) as? [String: Any] {
                        workingData = dic
                        appInstance.ko_afConversion = dic
                    }
                } catch {
                    // Ignore deserialization error
                }
            }
        }
        
        let deviceUUID = appInstance.ko_uuid
        let userIdentifier = appInstance.ko_userId
        let mainBundle = Bundle.main
        var appVersion = ""
        if let ver = mainBundle.infoDictionary?["CFBundleShortVersionString"] as? String {
            appVersion = ver
        }
        let packageId = appInstance.ko_pkg
        
        let extractValue: ([String: Any]?, String) -> Any = { dict, key in
            return dict?[key] ?? ""
        }
        
        var params: [String: Any] = [:]
        params["attributionSdk"] = "AF"
        params["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
        params["pkg"] = packageId
        params["ver"] = appVersion
        params["device-id"] = deviceUUID
        params["userId"] = userIdentifier
        params["utmSource"] = extractValue(workingData, "utm_source")
        params["adgroupId"] = extractValue(workingData, "adgroup_id")
        params["afStatus"] = extractValue(workingData, "af_status")
        params["agency"] = extractValue(workingData, "agency")
        params["campaign"] = extractValue(workingData, "campaign")
        params["campaignId"] = extractValue(workingData, "campaign_id")
        params["adset"] = extractValue(workingData, "adset")
        params["adsetId"] = extractValue(workingData, "adset_id")
        params["afChannel"] = extractValue(workingData, "af_channel")
        
        let apiURL = appInstance.ko_ascribeRecordReqs
        ko_networkClient.ko_post(url: apiURL, parameters: params, completion: { _ in })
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
        var sdkVersion = ""
        if let version = Adjust.sdkVersion() {
            sdkVersion = version
        }
        KoApp.default.ko_ajVersion = sdkVersion
        
        var needsTracking = false
        if #available(iOS 14, *) {
            needsTracking = true
        }
        
        if needsTracking {
            Adjust.requestTrackingAuthorization { [weak self] status in
                guard let self = self else {
                    return
                }
                self.ko_ajInit()
            }
        } else {
            ko_ajInit()
        }
    }
    
    func ko_ajInit() {
        let appToken = KoApp.default.ko_ajToken
        let environment = ADJEnvironmentProduction
        let config = ADJConfig(appToken: appToken, environment: environment)
        
        if config != nil {
            config!.delegate = self
            config!.sendInBackground = true
        }
        
        Adjust.appDidLaunch(config)
        
        let delaySeconds = 3.0
        let deadline = DispatchTime.now() + delaySeconds
        DispatchQueue.main.asyncAfter(deadline: deadline) { [weak self] in
            guard let self = self else { return }
            self.ko_didInit = true
            
            var index = 0
            while index < self.ko_eventsHasInit.count {
                let token = self.ko_eventsHasInit[index]
                let event = ADJEvent(eventToken: token)
                self.ko_reportEvent(event)
                index += 1
            }
            self.ko_eventsHasInit.removeAll()
        }
        
        let currentAttribution = Adjust.attribution()
        if currentAttribution != nil {
            adjustAttributionChanged(currentAttribution)
        }
        
        let notificationCenter = NotificationCenter.default
        let activeNotificationName = UIApplication.didBecomeActiveNotification
        let resignNotificationName = UIApplication.willResignActiveNotification
        notificationCenter.addObserver(self, selector: #selector(ko_didBecomeActive), name: activeNotificationName, object: nil)
        notificationCenter.addObserver(self, selector: #selector(ko_willResignActive), name: resignNotificationName, object: nil)
        
        Adjust.trackSubsessionStart()
    }
    
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        let purchaseToken = KoApp.default.ko_ajPurchaseToken
        let purchaseEvent = ADJEvent(eventToken: purchaseToken)
        
        if purchaseEvent != nil {
            purchaseEvent!.setRevenue(amount, currency: currency)
        }
        
        ko_reportEvent(purchaseEvent)
    }
    
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
        let isInitialized = ko_didInit
        if !isInitialized {
            let loginToken = KoApp.default.ko_ajLoginToken
            ko_eventsHasInit.append(loginToken)
            return
        }
        
        let token = KoApp.default.ko_ajLoginToken
        let loginEvent = ADJEvent(eventToken: token)
        ko_reportEvent(loginEvent)
    }
    
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
        let hasInitialized = ko_didInit
        if !hasInitialized {
            let registerToken = KoApp.default.ko_ajRegisterToken
            ko_eventsHasInit.append(registerToken)
            return
        }
        
        let token = KoApp.default.ko_ajRegisterToken
        let registerEvent = ADJEvent(eventToken: token)
        ko_reportEvent(registerEvent)
    }
    
    /// 发送Adjust创建订单事件
    func ko_ajCreateOrderEvent() {
        let createEvent: (String) -> ADJEvent? = { token in
            return ADJEvent(eventToken: token)
        }
        
        let appInstance = KoApp.default
        let tokenValue = appInstance.ko_ajCreateOrderToken
        let event = createEvent(tokenValue)
        
        ko_reportEvent(event)
    }
    
    func ko_reportEvent(_ event: ADJEvent?) {
        var shouldTrack = false
        if event != nil {
            shouldTrack = true
        } else {
            shouldTrack = true
        }
        
        if shouldTrack {
            let tracker: (ADJEvent?) -> Void = { evt in
                Adjust.trackEvent(evt)
            }
            tracker(event)
        }
    }
    
    /// 处理应用变为活跃状态
    @objc fileprivate func ko_didBecomeActive() {
        let sessionTrackers: [() -> Void] = [
            { Adjust.trackSubsessionStart() }
        ]
        
        var trackerIndex = 0
        while trackerIndex < sessionTrackers.count {
            let tracker = sessionTrackers[trackerIndex]
            tracker()
            trackerIndex += 1
        }
    }
    
    /// 处理应用即将变为非活跃状态
    @objc fileprivate func ko_willResignActive() {
        let endTrackers: [() -> Void] = [
            { Adjust.trackSubsessionEnd() }
        ]
        
        var idx = 0
        while idx < endTrackers.count {
            let endTracker = endTrackers[idx]
            endTracker()
            idx += 1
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
        var cachedData = false
        if data != nil {
            if let dictData = data!.dictionary() as? [String: Any] {
                do {
                    let jsonBytes = try JSONSerialization.data(withJSONObject: dictData, options: [])
                    let defaults = UserDefaults.standard
                    defaults.set(jsonBytes, forKey: "aj_data")
                    cachedData = true
                } catch {
                    cachedData = false
                }
            }
        }

        let appInstance = KoApp.default
        let attributionSDK = appInstance.ko_attribution_sdk
        if attributionSDK == "AF" {
            return
        }
        
        var workingAttribution = data
        if workingAttribution == nil {
            let defaults = UserDefaults.standard
            if let storedData = defaults.data(forKey: "aj_data") {
                do {
                    if let dic = try JSONSerialization.jsonObject(with: storedData, options: []) as? [String: Any] {
                        var adidValue = ""
                        if let adidStr = dic["adid"] as? String {
                            adidValue = adidStr
                        }
                        workingAttribution = ADJAttribution.data(withJsonDict: dic, adid: adidValue)
                        
                        var mappingKeys: [String] = []
                        mappingKeys.append("network")
                        mappingKeys.append("adgroup")
                        mappingKeys.append("creative")
                        mappingKeys.append("campaign")
                        var dataMap: [String: String] = [:]
                        for key in mappingKeys {
                            var value = ""
                            switch key {
                            case "network":
                                value = workingAttribution?.network ?? ""
                            case "adgroup":
                                value = workingAttribution?.adgroup ?? ""
                            case "creative":
                                value = workingAttribution?.creative ?? ""
                            case "campaign":
                                value = workingAttribution?.campaign ?? ""
                            default:
                                break
                            }
                            dataMap[key] = ko_urlEncoded(value)
                        }
                        appInstance.ko_ajData = dataMap
                    }
                } catch {
                    // Ignore deserialization error
                }
            }
        }
        
        let deviceUUID = appInstance.ko_uuid
        let userIdentifier = appInstance.ko_userId
        
        var appVersion = ""
        let mainBundle = Bundle.main
        if let infoDict = mainBundle.infoDictionary {
            if let ver = infoDict["CFBundleShortVersionString"] as? String {
                appVersion = ver
            }
        }
        
        let packageId = appInstance.ko_pkg
        
        let urlEncodeField: (ADJAttribution?, String) -> String = { [weak self] attr, field in
            guard let self = self else { return "" }
            var fieldValue = ""
            if field == "network" {
                fieldValue = attr?.network ?? ""
            } else if field == "adgroup" {
                fieldValue = attr?.adgroup ?? ""
            } else if field == "creative" {
                fieldValue = attr?.creative ?? ""
            } else if field == "campaign" {
                fieldValue = attr?.campaign ?? ""
            }
            return self.ko_urlEncoded(fieldValue)
        }
        
        var params: [String: Any] = [:]
        params["pkg"] = packageId
        params["ver"] = appVersion
        params["device-id"] = deviceUUID
        params["userId"] = userIdentifier
        params["utmSource"] = urlEncodeField(workingAttribution, "network")
        params["adgroupId"] = urlEncodeField(workingAttribution, "adgroup")
        params["adsetId"] = urlEncodeField(workingAttribution, "creative")
        params["campaignId"] = urlEncodeField(workingAttribution, "campaign")
        params["attributionSdk"] = attributionSDK
        
        var sdkVersionValue = ""
        if let ver = Adjust.sdkVersion() {
            sdkVersionValue = ver
        }
        params["attributionSdkVer"] = sdkVersionValue
        
        var emptyFields: [String] = []
        emptyFields.append("adset")
        emptyFields.append("afStatus")
        emptyFields.append("agency")
        emptyFields.append("afChannel")
        emptyFields.append("campaign")
        for field in emptyFields {
            params[field] = ""
        }
        
        let apiURL = appInstance.ko_ascribeRecordReqs
        ko_networkClient.ko_post(url: apiURL, parameters: params, completion: { _ in })
    }
}
