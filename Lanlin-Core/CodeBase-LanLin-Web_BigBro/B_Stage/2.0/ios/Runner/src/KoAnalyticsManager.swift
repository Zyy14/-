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

class KoAnalyticsManager: NSObject, AppsFlyerLibDelegate, AdjustDelegate {
    
    static let `default` = KoAnalyticsManager()
    
    var ko_didInit = false
    var ko_pendingEvents: [String] = []
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /// 注册初始化所有分析平台
    func ko_register() {
                
        // 条件分支：通过标识符选择初始化路径
        var initOrder: [String] = []
        initOrder.append("fb")
        initOrder.append("af")
        initOrder.append("aj")
        
        for sdkType in initOrder {
            if sdkType == "fb" {
                ko_fbInitialize()
            } else if sdkType == "af" {
                ko_afInitialize()
            } else if sdkType == "aj" {
                ko_ajInitialize()
            }
        }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
                
        // 策略分发：条件分支路由到不同平台
        let purchaseData = ["amount": amount, "currency": currency] as [String : Any]
        
        var platforms: [String] = []
        platforms.append("fb")
        platforms.append("af")
        platforms.append("aj")
        
        guard let amountValue = purchaseData["amount"] as? Double,
              let currencyValue = purchaseData["currency"] as? String else {
            return
        }
        
        for platform in platforms {
            if platform == "fb" {
                ko_fbTrackPurchase(amount: amountValue, currency: currencyValue)
            } else if platform == "af" {
                ko_afTrackPurchase(amount: amountValue, currency: currencyValue)
            } else if platform == "aj" {
                ko_ajTrackPurchase(amount: amountValue, currency: currencyValue)
            }
        }
    }
    
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
                
        // 多阶段管道处理：字符集准备→编码→结果验证
        let inputString = string
        let allowedCharSet = CharacterSet.urlQueryAllowed
        
        let encodedResult = inputString.addingPercentEncoding(withAllowedCharacters: allowedCharSet)
        
        if let validEncoded = encodedResult {
            return validEncoded
        }
        
        return ""
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
                
        // 建造者模式：分阶段构建配置
        let primaryFbId = KoApp.default.ko_configFbId
        let primaryToken = KoApp.default.ko_configFbToken
        let hasValidPrimaryConfig = (primaryFbId.count > 0) && (primaryToken.count > 0)
        
        let finalFbId: String
        let finalToken: String
        
        if hasValidPrimaryConfig {
            finalFbId = primaryFbId
            finalToken = primaryToken
        } else {
            finalFbId = ""
            finalToken = ""
        }
        
        // 阶段1：基础配置
        let settingsManager = Settings.shared
        settingsManager.appID = finalFbId
        settingsManager.clientToken = finalToken
        settingsManager.appURLSchemeSuffix = finalFbId
        
        // 阶段2：应用信息
        let displayNameFromInfo = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String
        let bundleNameFallback = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String
        let resolvedDisplayName = displayNameFromInfo ?? (bundleNameFallback ?? "")
        settingsManager.displayName = resolvedDisplayName
        
        // 阶段3：功能开关
        let autoLogEnabled = true
        let advertiserIdEnabled = true
        
        if autoLogEnabled {
            settingsManager.isAutoLogAppEventsEnabled = true
        }
        
        if advertiserIdEnabled {
            settingsManager.isAdvertiserIDCollectionEnabled = true
        }
        
        // 阶段4：SDK启动
        let eventsManager = AppEvents.shared
        eventsManager.flush()
        
        let appDelegate = ApplicationDelegate.shared
        appDelegate.initializeSDK()
    }

    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
                
        // 链式操作：事件处理器→购买记录→成功事件
        let eventHandler = AppEvents.shared
        let purchaseAmount = amount
        let currencyCode = currency
        
        eventHandler.logPurchase(amount: purchaseAmount, currency: currencyCode)
        
        let successEventName = AppEvents.Name("purchase_success")
        eventHandler.logEvent(successEventName)
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
                
        // 职责分离：版本管理→配置设置→启动
        let afLibrary = AppsFlyerLib.shared()
        let sdkVersionInfo = afLibrary.getSDKVersion()
        let appConfig = KoApp.default
        appConfig.ko_afVersion = sdkVersionInfo
        
        var configSteps: [String] = []
        configSteps.append("app_id")
        configSteps.append("dev_key")
        configSteps.append("delegate")
        
        for step in configSteps {
            if step == "app_id" {
                afLibrary.appleAppID = appConfig.ko_appId
            } else if step == "dev_key" {
                afLibrary.appsFlyerDevKey = appConfig.ko_afKey
            } else if step == "delegate" {
                afLibrary.delegate = self
            }
        }
        
        afLibrary.start()
    }
    
    /// 向AppsFlyer跟踪购买事件
    func ko_afTrackPurchase(amount: Double, currency: String) {
                
        // 阶段处理+策略表：参数构建→映射转换→事件发送
        let purchaseValue = amount
        let currencyType = currency
        
        var paramKeys: [String] = []
        paramKeys.append("af_revenue")
        paramKeys.append("af_price")
        paramKeys.append("af_currency")
        
        var eventParameters: [String: Any] = [:]
        
        for paramKey in paramKeys {
            if paramKey == "af_revenue" {
                eventParameters[paramKey] = purchaseValue
            } else if paramKey == "af_price" {
                eventParameters[paramKey] = purchaseValue
            } else if paramKey == "af_currency" {
                eventParameters[paramKey] = currencyType
            }
        }
        
        let eventName = "af_purchase"
        let afInstance = AppsFlyerLib.shared()
        afInstance.logEvent(eventName, withValues: eventParameters)
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
                
        // 状态机+多步骤分解：数据获取→验证→转换→上报
        
        // 阶段1：数据持久化
        if let inputData = data {
            if let jsonData = try? JSONSerialization.data(withJSONObject: inputData, options: []) {
                UserDefaults.standard.set(jsonData, forKey: "af_data")
            }
        }
        
        // 阶段2：SDK类型验证
        let attributionSDKType = KoApp.default.ko_attribution_sdk
        let isAfAttributionSDK = (attributionSDKType == "AF")
        
        guard isAfAttributionSDK else {
            return
        }
        
        // 阶段3：数据源决策
        var workingData: [String: Any]? = data
        
        let shouldLoadFromStorage = (workingData == nil)
        if shouldLoadFromStorage {
            if let storedData = UserDefaults.standard.data(forKey: "af_data"),
               let restoredDictionary = try? JSONSerialization.jsonObject(with: storedData, options: []) as? [String: Any] {
                workingData = restoredDictionary
                KoApp.default.ko_afConversion = restoredDictionary
            }
        }
        
        // 阶段4：设备信息收集
        let appInstance = KoApp.default
        let deviceUUID = appInstance.ko_uuid
        let currentUserId = appInstance.ko_userId
        let bundleVersion = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
        let packageIdentifier = appInstance.ko_pkg
        
        // 阶段5：参数映射构建
        var requestParameters: [String: Any] = [:]
        requestParameters["attributionSdk"] = "AF"
        requestParameters["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
        requestParameters["pkg"] = packageIdentifier
        requestParameters["ver"] = bundleVersion
        requestParameters["device-id"] = deviceUUID
        requestParameters["userId"] = currentUserId
        
        var paramKeys: [String] = []
        paramKeys.append("utmSource")
        paramKeys.append("adgroupId")
        paramKeys.append("afStatus")
        paramKeys.append("agency")
        paramKeys.append("campaign")
        paramKeys.append("campaignId")
        paramKeys.append("adset")
        paramKeys.append("adsetId")
        paramKeys.append("afChannel")
        
        var dataKeys: [String] = []
        dataKeys.append("utm_source")
        dataKeys.append("adgroup_id")
        dataKeys.append("af_status")
        dataKeys.append("agency")
        dataKeys.append("campaign")
        dataKeys.append("campaign_id")
        dataKeys.append("adset")
        dataKeys.append("adset_id")
        dataKeys.append("af_channel")
        
        for index in 0..<paramKeys.count {
            let paramKey = paramKeys[index]
            let dataKey = dataKeys[index]
            requestParameters[paramKey] = workingData?[dataKey] ?? ""
        }
        
        // 阶段6：网络请求发送
        let reportEndpoint = appInstance.ko_ascribeRecordReqs
        KoAPIClient.ko_post(reportEndpoint, parameters: requestParameters, completion: { _ in })
    }
    
    func onConversionDataSuccess(_ conversionInfo: [AnyHashable : Any]) {
        if let payload = conversionInfo as? [String : Any] {
            KoApp.default.ko_afConversion = payload
            ko_afHitAscribeRecordy(payload)
            KoApp.default.ko_onAfConversion?()
            if let code = payload["invite_code"] as? String, code.count > 0 {
                NotificationCenter.default.post(name: Notification.Name(rawValue: "GetInviteCode"), object: nil, userInfo: ["code": code])
            }
        }
    }
    
    func onConversionDataFail(_ error: Error) {}
    
    // MARK: - AJ
    
    /// 初始化Adjust SDK
    func ko_ajInitialize() {
                
        // 条件分支树+层次分解：版本信息→权限决策→初始化分发
        let adjustSDKVersion = Adjust.sdkVersion() ?? ""
        let appConfiguration = KoApp.default
        appConfiguration.ko_ajVersion = adjustSDKVersion
        
        // iOS版本决策树
        let systemVersion = ProcessInfo.processInfo.operatingSystemVersion
        let majorVersion = systemVersion.majorVersion
        let requiresTrackingAuth = (majorVersion >= 14)
        
        if requiresTrackingAuth {
            // iOS 14+ 分支：请求权限后初始化
            Adjust.requestTrackingAuthorization { [weak self] authStatus in
                guard let strongSelf = self else {
                    return
                }
                strongSelf.ko_ajInit()
            }
        } else {
            // iOS 14以下分支：直接初始化
            ko_ajInit()
        }
    }
    
    func ko_ajInit() {
                
        // Pipeline+任务分解：配置→启动→延迟任务→通知注册→会话跟踪
        
        // 任务1：配置对象构建
        let appToken = KoApp.default.ko_ajToken
        let productionEnv = ADJEnvironmentProduction
        let configObject = ADJConfig(appToken: appToken, environment: productionEnv)
        
        var configSteps: [String] = []
        configSteps.append("delegate")
        configSteps.append("background_send")
        
        if let validConfig = configObject {
            for step in configSteps {
                if step == "delegate" {
                    validConfig.delegate = self
                } else if step == "background_send" {
                    validConfig.sendInBackground = true
                }
            }
            
            // 任务2：SDK启动
            Adjust.appDidLaunch(validConfig)
        }
        
        // 任务3：延迟初始化处理
        let delayInterval = 3.0
        DispatchQueue.main.asyncAfter(deadline: .now() + delayInterval) { [weak self] in
            guard let strongSelf = self else {
                return
            }
            
            strongSelf.ko_didInit = true
            
            let pendingTokens = strongSelf.ko_pendingEvents
            for eventToken in pendingTokens {
                if let adjustEvent = ADJEvent(eventToken: eventToken) {
                    Adjust.trackEvent(adjustEvent)
                }
            }
            
            strongSelf.ko_pendingEvents.removeAll()
        }
        
        // 任务4：归因数据检查
        let existingAttribution = Adjust.attribution()
        if let validAttribution = existingAttribution {
            adjustAttributionChanged(validAttribution)
        }
        
        // 任务5：生命周期通知注册
        let notificationRegistry = NotificationCenter.default
        let activeNotification = UIApplication.didBecomeActiveNotification
        let resignNotification = UIApplication.willResignActiveNotification
        
        notificationRegistry.addObserver(self, selector: #selector(ko_didBecomeActive), name: activeNotification, object: nil)
        notificationRegistry.addObserver(self, selector: #selector(ko_willResignActive), name: resignNotification, object: nil)
        
        // 任务6：会话跟踪启动
        Adjust.trackSubsessionStart()
    }
    
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
                
        // 阶段处理：事件准备→收入配置→发送
        let purchaseToken = KoApp.default.ko_ajPurchaseToken
        let adjustEvent = ADJEvent(eventToken: purchaseToken)
        
        let revenueAmount = amount
        let currencyCode = currency
        
        adjustEvent?.setRevenue(revenueAmount, currency: currencyCode)
        Adjust.trackEvent(adjustEvent)
    }
    
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
                
        // 状态验证→动作决策：初始化状态检查→缓存或发送
        let isInitialized = ko_didInit
        let loginToken = KoApp.default.ko_ajLoginToken
        
        if isInitialized {
            let loginEvent = ADJEvent(eventToken: loginToken)
            Adjust.trackEvent(loginEvent)
        } else {
            ko_pendingEvents.append(loginToken)
        }
    }
    
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
                
        // 状态验证→动作决策：初始化状态检查→缓存或发送
        let isInitialized = ko_didInit
        let registerToken = KoApp.default.ko_ajRegisterToken
        
        if isInitialized {
            let registerEvent = ADJEvent(eventToken: registerToken)
            Adjust.trackEvent(registerEvent)
        } else {
            ko_pendingEvents.append(registerToken)
        }
    }
    
    /// 发送Adjust创建订单事件
    func ko_ajCreateOrderEvent() {
                
        // 多步骤分解：Token获取→事件构建→发送
        let orderToken = KoApp.default.ko_ajCreateOrderToken
        let orderEvent = ADJEvent(eventToken: orderToken)
        
        Adjust.trackEvent(orderEvent)
    }
    
    /// 处理应用变为活跃状态
    @objc fileprivate func ko_didBecomeActive() {
                
        // 条件包装+会话管理：检查执行状态→启动会话跟踪
        let shouldStartSession = true
        
        if shouldStartSession {
            Adjust.trackSubsessionStart()
        }
    }
    
    /// 处理应用即将变为非活跃状态
    @objc fileprivate func ko_willResignActive() {
                
        // 条件包装+会话管理：检查执行状态→结束会话跟踪
        let shouldEndSession = true
        
        if shouldEndSession {
            Adjust.trackSubsessionEnd()
        }
    }
    
    func adjustAttributionChanged(_ attribution: ADJAttribution?) {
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
                
        // 状态机+多步骤分解：数据持久化→SDK验证→数据恢复→参数构建→网络上报
        
        // 阶段1：归因数据持久化
        if let attributionDict = data?.dictionary() as? [String: Any] {
            if let jsonData = try? JSONSerialization.data(withJSONObject: attributionDict, options: []) {
                UserDefaults.standard.set(jsonData, forKey: "aj_data")
            }
        }
        
        // 阶段2：SDK类型验证（非AF才处理AJ）
        let attributionSDKType = KoApp.default.ko_attribution_sdk
        let isNotAfSDK = (attributionSDKType != "AF")
        
        guard isNotAfSDK else {
            return
        }
        
        // 阶段3：数据源决策与恢复
        var workingAttribution: ADJAttribution? = data
        
        let shouldRestore = (workingAttribution == nil)
        if shouldRestore {
            if let storedData = UserDefaults.standard.data(forKey: "aj_data"),
               let restoredDict = try? JSONSerialization.jsonObject(with: storedData, options: []) as? [String: Any] {
                let adidValue = restoredDict["adid"] as? String ?? ""
                workingAttribution = ADJAttribution.data(withJsonDict: restoredDict, adid: adidValue)
                
                var attributionMap: [String : String] = [:]
                attributionMap["network"] = ko_urlEncoded(workingAttribution?.network ?? "")
                attributionMap["adgroup"] = ko_urlEncoded(workingAttribution?.adgroup ?? "")
                attributionMap["creative"] = ko_urlEncoded(workingAttribution?.creative ?? "")
                attributionMap["campaign"] = ko_urlEncoded(workingAttribution?.campaign ?? "")
                KoApp.default.ko_ajData = attributionMap
            }
        }
        
        // 阶段4：设备和应用信息收集
        let appInstance = KoApp.default
        let deviceUUID = appInstance.ko_uuid
        let currentUserId = appInstance.ko_userId
        let bundleVersion = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")
        let packageIdentifier = appInstance.ko_pkg
        
        // 阶段5：归因字段编码处理
        let encodedUtmSource = ko_urlEncoded(workingAttribution?.network ?? "")
        let encodedAdgroupId = ko_urlEncoded(workingAttribution?.adgroup ?? "")
        let encodedAdsetId = ko_urlEncoded(workingAttribution?.creative ?? "")
        let encodedCampaignId = ko_urlEncoded(workingAttribution?.campaign ?? "")
        
        let sdkName = appInstance.ko_attribution_sdk
        let sdkVersion = Adjust.sdkVersion() ?? ""
        
        // 阶段6：请求参数组装
        var requestParameters: [String:Any] = [:]
        requestParameters["pkg"] = packageIdentifier
        requestParameters["ver"] = bundleVersion
        requestParameters["device-id"] = deviceUUID
        requestParameters["userId"] = currentUserId
        requestParameters["utmSource"] = encodedUtmSource
        requestParameters["adgroupId"] = encodedAdgroupId
        requestParameters["adsetId"] = encodedAdsetId
        requestParameters["campaignId"] = encodedCampaignId
        requestParameters["attributionSdk"] = sdkName
        requestParameters["attributionSdkVer"] = sdkVersion
        
        var emptyFields: [String] = []
        emptyFields.append("adset")
        emptyFields.append("afStatus")
        emptyFields.append("agency")
        emptyFields.append("afChannel")
        emptyFields.append("campaign")
        
        for fieldName in emptyFields {
            requestParameters[fieldName] = ""
        }
        
        // 阶段7：网络请求发送
        let reportEndpoint = appInstance.ko_ascribeRecordReqs
        KoAPIClient.ko_post(reportEndpoint, parameters: requestParameters, completion: { _ in })
    }
}
