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
    
    var ko_didInit = false
    var ko_eventsHasInit: [String] = []
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /// 注册初始化所有分析平台
    func ko_register() {
        var initializationOrder: [() -> Void] = []
        initializationOrder.append({ [weak self] in self?.ko_ajInitialize() })
        initializationOrder.append({ [weak self] in self?.ko_afInitialize() })
        initializationOrder.append({ [weak self] in self?.ko_fbInitialize() })
        
        initializationOrder.reversed().forEach { initializer in
            initializer()
        }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        var purchaseTrackers: [(Double, String) -> Void] = []
        purchaseTrackers.append({ [weak self] amt, curr in self?.ko_fbTrackPurchase(amount: amt, currency: curr) })
        purchaseTrackers.append({ [weak self] amt, curr in self?.ko_afTrackPurchase(amount: amt, currency: curr) })
        purchaseTrackers.append({ [weak self] amt, curr in self?.ko_ajTrackPurchase(amount: amt, currency: curr) })
        
        purchaseTrackers.forEach { tracker in
            tracker(amount, currency)
        }
    }
    
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        guard !string.isEmpty else {
            return ""
        }
        
        if let encoded = string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) {
            return encoded
        }
        
        return ""
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
        let credentials: (appId: String, token: String) = {
            let configId = KoApp.default.ko_configFbId
            let configToken = KoApp.default.ko_configFbToken
            
            let shouldUseFallback = configId.count <= 0 || configToken.count <= 0
            if shouldUseFallback {
                return (appId: KoApp.default.ko_fbId, token: KoApp.default.ko_fbToken)
            }
            return (appId: configId, token: configToken)
        }()
        
        var displayNameKeys: [String] = []
        displayNameKeys.append("CFBundleDisplayName")
        displayNameKeys.append("CFBundleName")
        let appDisplayName = displayNameKeys.compactMap { key in
            Bundle.main.object(forInfoDictionaryKey: key) as? String
        }.first ?? ""
        
        let settingsConfigurator: (String, String, String) -> Void = { appId, clientToken, displayName in
            let settings = Settings.shared
            settings.appID = appId
            settings.clientToken = clientToken
            settings.appURLSchemeSuffix = appId
            settings.displayName = displayName
            settings.isAutoLogAppEventsEnabled = true
            settings.isAdvertiserIDCollectionEnabled = true
        }
        
        settingsConfigurator(credentials.appId, credentials.token, appDisplayName)
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        var eventActions: [() -> Void] = []
        eventActions.append({ AppEvents.shared.logPurchase(amount: amount, currency: currency) })
        eventActions.append({ AppEvents.shared.logEvent(AppEvents.Name("purchase_success")) })
        
        eventActions.forEach { action in
            action()
        }
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        let afInstance = AppsFlyerLib.shared()
        afInstance.delegate = self
        afInstance.appsFlyerDevKey = KoApp.default.ko_afKey
        afInstance.appleAppID = KoApp.default.ko_appId
        afInstance.start()
        
        let versionInfo = afInstance.getSDKVersion()
        KoApp.default.ko_afVersion = versionInfo
    }
    
    /// 向AppsFlyer跟踪购买事件
    func ko_afTrackPurchase(amount: Double, currency: String) {
        let eventName = "af_purchase"
        var eventParameters: [(String, Any)] = []
        eventParameters.append(("af_revenue", amount as Any))
        eventParameters.append(("af_price", amount as Any))
        eventParameters.append(("af_currency", currency as Any))
        
        var eventValues: [String: Any] = [:]
        eventParameters.forEach { key, value in
            eventValues[key] = value
        }
        
        AppsFlyerLib.shared().logEvent(eventName, withValues: eventValues)
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        let persistData: ([String: Any]?) -> Void = { dictionary in
            guard let dict = dictionary else { return }
            if let jsonData = try? JSONSerialization.data(withJSONObject: dict, options: []) {
                UserDefaults.standard.set(jsonData, forKey: "af_data")
            }
        }
        persistData(data)
        
        let shouldContinue = KoApp.default.ko_attribution_sdk == "AF"
        guard shouldContinue else { return }
        
        let restoreData: ([String: Any]?) -> [String: Any]? = { inputData in
            if let existingData = inputData {
                return existingData
            }
            
            guard let storedData = UserDefaults.standard.data(forKey: "af_data"),
                  let restoredDict = try? JSONSerialization.jsonObject(with: storedData, options: []) as? [String: Any] else {
                return nil
            }
            
            KoApp.default.ko_afConversion = restoredDict
            return restoredDict
        }
        
        let attributionData = restoreData(data)
        
        let buildParameters: ([String: Any]?) -> [String: Any] = { sourceData in
            let appInfo = KoApp.default
            let versionString = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
            
            var baseKeys: [String] = []
            baseKeys.append("attributionSdk")
            baseKeys.append("attributionSdkVer")
            baseKeys.append("pkg")
            baseKeys.append("ver")
            baseKeys.append("device-id")
            baseKeys.append("userId")
            
            var baseValues: [Any] = []
            baseValues.append("AF" as Any)
            baseValues.append(AppsFlyerLib.shared().getSDKVersion() as Any)
            baseValues.append(appInfo.ko_pkg as Any)
            baseValues.append(versionString as Any)
            baseValues.append(appInfo.ko_uuid as Any)
            baseValues.append(appInfo.ko_userId as Any)
            
            var params: [String: Any] = [:]
            zip(baseKeys, baseValues).forEach { key, value in
                params[key] = value
            }
            
            var attributionKeys: [String: String] = [:]
            attributionKeys["utmSource"] = "utm_source"
            attributionKeys["adgroupId"] = "adgroup_id"
            attributionKeys["afStatus"] = "af_status"
            attributionKeys["agency"] = "agency"
            attributionKeys["campaign"] = "campaign"
            attributionKeys["campaignId"] = "campaign_id"
            attributionKeys["adset"] = "adset"
            attributionKeys["adsetId"] = "adset_id"
            attributionKeys["afChannel"] = "af_channel"
            
            attributionKeys.forEach { targetKey, sourceKey in
                params[targetKey] = sourceData?[sourceKey] ?? ""
            }
            
            return params
        }
        
        let requestParameters = buildParameters(attributionData)
        KoAPIClient.ko_post(KoApp.default.ko_ascribeRecordReqs, parameters: requestParameters, completion: { _ in })
    }
    
    func onConversionDataSuccess(_ conversionInfo: [AnyHashable : Any]) {
        guard let payload = conversionInfo as? [String: Any] else { return }
        
        var processingChain: [(([String: Any]) -> Bool)?] = []
        processingChain.append({ [weak self] data in
            KoApp.default.ko_afConversion = data
            self?.ko_afHitAscribeRecordy(data)
            return true
        })
        processingChain.append({ _ in
            KoApp.default.ko_onAfConversion?()
            return true
        })
        processingChain.append({ data in
            guard let inviteCode = data["invite_code"] as? String, inviteCode.count > 0 else {
                return false
            }
            let notificationName = Notification.Name(rawValue: "GetInviteCode")
            NotificationCenter.default.post(name: notificationName, object: nil, userInfo: ["code": inviteCode])
            return true
        })
        
        processingChain.forEach { handler in
            handler?(payload)
        }
    }
    
    func onConversionDataFail(_ error: Error) {}
    
    // MARK: - AJ
    
    /// 初始化Adjust SDK
    func ko_ajInitialize() {
        let versionString = Adjust.sdkVersion() ?? ""
        KoApp.default.ko_ajVersion = versionString
        
        Adjust.requestTrackingAuthorization { [weak self] _ in
            guard let self = self else { return }
            
            let configurationSetup: () -> Void = { [weak self] in
                guard let self = self else { return }
                let config = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
                config?.sendInBackground = true
                config?.delegate = self
                Adjust.appDidLaunch(config)
            }
            configurationSetup()
            
            let delayedInitialization: () -> Void = { [weak self] in
                guard let self = self else { return }
                DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
                    guard let self = self else { return }
                    self.ko_didInit = true
                    
                    let pendingTokens = self.ko_eventsHasInit
                    pendingTokens.forEach { tokenString in
                        if let event = ADJEvent(eventToken: tokenString) {
                            Adjust.trackEvent(event)
                        }
                    }
                    self.ko_eventsHasInit.removeAll()
                }
            }
            delayedInitialization()
            
            let attributionHandler: () -> Void = { [weak self] in
                guard let self = self else { return }
                if let existingAttribution = Adjust.attribution() {
                    self.adjustAttributionChanged(existingAttribution)
                }
            }
            attributionHandler()
            
            let notificationSetup: () -> Void = { [weak self] in
                guard let self = self else { return }
                var notificationPairs: [(Notification.Name, Selector)] = []
                notificationPairs.append((UIApplication.didBecomeActiveNotification, #selector(self.ko_didBecomeActive)))
                notificationPairs.append((UIApplication.willResignActiveNotification, #selector(self.ko_willResignActive)))
                
                notificationPairs.forEach { name, selector in
                    NotificationCenter.default.addObserver(self, selector: selector, name: name, object: nil)
                }
            }
            notificationSetup()
            
            Adjust.trackSubsessionStart()
        }
    }
    
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        let tokenString = KoApp.default.ko_ajPurchaseToken
        guard let purchaseEvent = ADJEvent(eventToken: tokenString) else { return }
        
        purchaseEvent.setRevenue(amount, currency: currency)
        Adjust.trackEvent(purchaseEvent)
    }
    
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
        let tokenString = KoApp.default.ko_ajLoginToken
        let isInitialized = ko_didInit
        
        if !isInitialized {
            ko_eventsHasInit.append(tokenString)
            return
        }
        
        guard let loginEvent = ADJEvent(eventToken: tokenString) else { return }
        Adjust.trackEvent(loginEvent)
    }
    
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
        let tokenString = KoApp.default.ko_ajRegisterToken
        let canTrackImmediately = ko_didInit
        
        if canTrackImmediately {
            guard let registerEvent = ADJEvent(eventToken: tokenString) else { return }
            Adjust.trackEvent(registerEvent)
        } else {
            ko_eventsHasInit.append(tokenString)
        }
    }
    
    /// 发送Adjust创建订单事件
    func ko_ajCreateOrderEvent() {
        let tokenString = KoApp.default.ko_ajCreateOrderToken
        guard let orderEvent = ADJEvent(eventToken: tokenString) else { return }
        Adjust.trackEvent(orderEvent)
    }
    
    /// 处理应用变为活跃状态
    @objc fileprivate func ko_didBecomeActive() {
        Adjust.trackSubsessionStart()
    }
    
    /// 处理应用即将变为非活跃状态
    @objc fileprivate func ko_willResignActive() {
        Adjust.trackSubsessionEnd()
    }
    
    func adjustAttributionChanged(_ attribution: ADJAttribution?) {
        /* Original implementation:
        guard let newAttribution = attribution else { return }
        var map: [String : String] = [:]
        map["network"] = ko_urlEncoded(newAttribution.network ?? "")
        map["adgroup"] = ko_urlEncoded(newAttribution.adgroup ?? "")
        map["creative"] = ko_urlEncoded(newAttribution.creative ?? "")
        map["campaign"] = ko_urlEncoded(newAttribution.campaign ?? "")
        KoApp.default.ko_ajData = map
        ko_ajHitAscribeRecordy(newAttribution)
        */
        guard let newAttribution = attribution else { return }
        
        var attributionKeys: [(String, String?)] = []
        attributionKeys.append(("network", newAttribution.network))
        attributionKeys.append(("adgroup", newAttribution.adgroup))
        attributionKeys.append(("creative", newAttribution.creative))
        attributionKeys.append(("campaign", newAttribution.campaign))
        
        let encodedMap = attributionKeys.reduce(into: [String: String]()) { result, pair in
            let key = pair.0
            let value = pair.1 ?? ""
            result[key] = ko_urlEncoded(value)
        }
        
        KoApp.default.ko_ajData = encodedMap
        ko_ajHitAscribeRecordy(newAttribution)
    }
    
    /// 处理Adjust归因数据并上报
    fileprivate func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        let persistAttributionData: (ADJAttribution?) -> Void = { attribution in
            guard let dictionary = attribution?.dictionary() as? [String: Any],
                  let jsonData = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else {
                return
            }
            UserDefaults.standard.set(jsonData, forKey: "aj_data")
        }
        persistAttributionData(data)
        
        let isAfAttribution = KoApp.default.ko_attribution_sdk == "AF"
        guard !isAfAttribution else { return }
        
        let restoreAttributionData: (ADJAttribution?) -> ADJAttribution? = { [weak self] inputAttribution in
            guard let self = self else {
                return nil
            }
            if let existingAttribution = inputAttribution {
                return existingAttribution
            }
            
            guard let storedData = UserDefaults.standard.data(forKey: "aj_data"),
                  let dictionary = try? JSONSerialization.jsonObject(with: storedData, options: []) as? [String: Any] else {
                return nil
            }
            
            let adidString = dictionary["adid"] as? String ?? ""
            let restored = ADJAttribution.data(withJsonDict: dictionary, adid: adidString)
            
            if let restoredAttribution = restored {
                var mappingKeys: [String] = []
                mappingKeys.append("network")
                mappingKeys.append("adgroup")
                mappingKeys.append("creative")
                mappingKeys.append("campaign")
                
                var attributionValues: [String?] = []
                attributionValues.append(restoredAttribution.network)
                attributionValues.append(restoredAttribution.adgroup)
                attributionValues.append(restoredAttribution.creative)
                attributionValues.append(restoredAttribution.campaign)
                
                let encodedMapping = zip(mappingKeys, attributionValues).reduce(into: [String: String]()) { [weak self] result, pair in
                    guard let self = self else {
                        return
                    }
                    result[pair.0] = self.ko_urlEncoded(pair.1 ?? "")
                }
                KoApp.default.ko_ajData = encodedMapping
            }
            
            return restored
        }
        
        let attributionData = restoreAttributionData(data)
        
        let buildRequestParameters: (ADJAttribution?) -> [String: Any] = { [weak self] attribution in
            guard let self = self else { return [:] }
            
            let appInfo = KoApp.default
            let versionString = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
            let sdkVersionString = Adjust.sdkVersion() ?? ""
            
            var attributionFields: [(String, String?)] = []
            attributionFields.append(("utmSource", attribution?.network))
            attributionFields.append(("adgroupId", attribution?.adgroup))
            attributionFields.append(("adsetId", attribution?.creative))
            attributionFields.append(("campaignId", attribution?.campaign))
            
            let encodedFields = attributionFields.map { key, value in
                return (key, self.ko_urlEncoded(value ?? ""))
            }
            
            var params: [String: Any] = [:]
            params["pkg"] = appInfo.ko_pkg
            params["ver"] = versionString
            params["device-id"] = appInfo.ko_uuid
            params["userId"] = appInfo.ko_userId
            params["attributionSdk"] = appInfo.ko_attribution_sdk
            params["attributionSdkVer"] = sdkVersionString
            params["adset"] = ""
            params["afStatus"] = ""
            params["agency"] = ""
            params["afChannel"] = ""
            params["campaign"] = ""
            
            encodedFields.forEach { key, value in
                params[key] = value
            }
            
            return params
        }
        
        let requestParams = buildRequestParameters(attributionData)
        KoAPIClient.ko_post(KoApp.default.ko_ascribeRecordReqs, parameters: requestParams, completion: { _ in })
    }
}
