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
    var ko_pendingAttributionData: [String: Any]?
    var ko_initializationHandlers: [() -> Void] = []
    
    private lazy var ko_networkClient: KoNetworkClient = {
        return KoDependencyContainer.default.ko_networkClient
    }()
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /* 原实现保留：
    func ko_register() {
        ko_fbInitialize()
        ko_afInitialize()
        ko_ajInitialize()
    }
    */
    /// 注册初始化所有分析平台
    func ko_register() {
        let ko_sdkInitializers: [() -> Void] = [
            { self.ko_fbInitialize() },
            { self.ko_afInitialize() },
            { self.ko_ajInitialize() }
        ]
        ko_sdkInitializers.forEach { $0() }
    }
    
    /* 原实现保留：
    func ko_trackPurchase(amount: Double, currency: String) {
        ko_fbTrackPurchase(amount: amount, currency: currency)
        ko_afTrackPurchase(amount: amount, currency: currency)
        ko_ajTrackPurchase(amount: amount, currency: currency)
    }
    */
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        let ko_purchaseData: [String: Any] = ["amount": amount, "currency": currency]
        ko_dispatchPurchaseEvent(ko_purchaseData)
    }
    
    /// 分发购买事件到各平台
    private func ko_dispatchPurchaseEvent(_ data: [String: Any]) {
        let amount = data["amount"] as! Double
        let currency = data["currency"] as! String
        
        let ko_trackingActions: [(Double, String) -> Void] = [
            ko_fbTrackPurchase,
            ko_afTrackPurchase,
            ko_ajTrackPurchase
        ]
        
        ko_trackingActions.forEach { $0(amount, currency) }
    }
    
    /* 原实现保留：
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        return string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
    }
    */
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        let ko_allowedChars = CharacterSet.urlQueryAllowed
        let ko_encodedResult = string.addingPercentEncoding(withAllowedCharacters: ko_allowedChars)
        return ko_encodedResult ?? ""
    }
    
    //MARK: - FB
    
    /* 原实现保留：
    func ko_fbInitialize() {
        var fbId = KoApp.default.ko_configFbId
        var token = KoApp.default.ko_configFbToken
        if fbId.count <= 0 || token.count <= 0 {
            fbId = ""
            token = ""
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
    */
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
        let ko_fbCredentials = ko_extractFbCredentials()
        ko_configureFbSettings(ko_fbCredentials)
        ko_activateFbSdk()
    }
    
    /// 提取FB凭证
    private func ko_extractFbCredentials() -> [String: String] {
        let ko_rawFbId = KoApp.default.ko_configFbId
        let ko_rawToken = KoApp.default.ko_configFbToken
        
        let ko_isValid = ko_rawFbId.count > 0 && ko_rawToken.count > 0
        
        return [
            "appId": ko_isValid ? ko_rawFbId : "",
            "token": ko_isValid ? ko_rawToken : ""
        ]
    }
    
    /// 配置FB设置
    private func ko_configureFbSettings(_ credentials: [String: String]) {
        let ko_settings = Settings.shared
        ko_settings.appID = credentials["appId"] ?? ""
        ko_settings.clientToken = credentials["token"] ?? ""
        ko_settings.appURLSchemeSuffix = credentials["appId"] ?? ""
        ko_settings.displayName = ko_getAppDisplayName()
        ko_settings.isAutoLogAppEventsEnabled = true
        ko_settings.isAdvertiserIDCollectionEnabled = true
    }
    
    /// 获取应用显示名称
    private func ko_getAppDisplayName() -> String {
        let ko_bundleInfo = Bundle.main.infoDictionary
        let ko_displayNameKey = "CFBundleDisplayName"
        let ko_nameKey = "CFBundleName"
        
        if let ko_displayName = ko_bundleInfo?[ko_displayNameKey] as? String {
            return ko_displayName
        }
        
        if let ko_name = ko_bundleInfo?[ko_nameKey] as? String {
            return ko_name
        }
        
        return ""
    }
    
    /// 激活FB SDK
    private func ko_activateFbSdk() {
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    /* 原实现保留：
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        AppEvents.shared.logPurchase(amount: amount, currency: currency)
        AppEvents.shared.logEvent(AppEvents.Name("purchase_success"))
    }
    */
    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        let ko_eventLogger = AppEvents.shared
        ko_eventLogger.logPurchase(amount: amount, currency: currency)
        let ko_successEventName = AppEvents.Name("purchase_success")
        ko_eventLogger.logEvent(ko_successEventName)
    }
    
    //MARK: - AF
    
    /* 原实现保留：
    func ko_afInitialize() {
        KoApp.default.ko_afVersion = AppsFlyerLib.shared().getSDKVersion()
        
        let af = AppsFlyerLib.shared()
        af.appleAppID = KoApp.default.ko_appId
        af.appsFlyerDevKey = KoApp.default.ko_afKey
        af.delegate = self
        af.start()
    }
    */
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        let ko_afInstance = AppsFlyerLib.shared()
        KoApp.default.ko_afVersion = ko_afInstance.getSDKVersion()
        
        ko_setupAfConfiguration(ko_afInstance)
        ko_afInstance.start()
    }
    
    /// 设置AF配置
    private func ko_setupAfConfiguration(_ instance: AppsFlyerLib) {
        let ko_appContext = KoApp.default
        instance.appleAppID = ko_appContext.ko_appId
        instance.appsFlyerDevKey = ko_appContext.ko_afKey
        instance.delegate = self
    }
    
    /// 向AppsFlyer跟踪购买事件
    func ko_afTrackPurchase(amount: Double, currency: String) {
        let ko_eventName = "af_purchase"
        let ko_eventValues: [String: Any] = [
            "af_revenue": amount,
            "af_price": amount,
            "af_currency": currency
        ]
        AppsFlyerLib.shared().logEvent(ko_eventName, withValues: ko_eventValues)
    }
    
    /* 原实现保留：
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
        var parameters: [String: Any] = [:]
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
        ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
    }
    */
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        ko_persistAfAttributionData(data)
        
        guard ko_shouldProcessAfAttribution() else { return }
        
        let ko_finalData = ko_resolveAfAttributionData(data)
        let ko_uploadParams = ko_buildAfAttributionParams(ko_finalData)
        ko_submitAttributionRecord(ko_uploadParams)
    }
    
    /// 持久化AF归因数据
    private func ko_persistAfAttributionData(_ data: [String: Any]?) {
        guard let ko_validData = data else { return }
        
        let ko_serialized = try? JSONSerialization.data(withJSONObject: ko_validData, options: [])
        if let ko_jsonData = ko_serialized {
            UserDefaults.standard.set(ko_jsonData, forKey: "af_data")
        }
    }
    
    /// 判断是否应处理AF归因
    private func ko_shouldProcessAfAttribution() -> Bool {
        return KoApp.default.ko_attribution_sdk == "AF"
    }
    
    /// 解析AF归因数据
    private func ko_resolveAfAttributionData(_ data: [String: Any]?) -> [String: Any]? {
        if let ko_providedData = data {
            return ko_providedData
        }
        
        guard let ko_cachedData = UserDefaults.standard.data(forKey: "af_data"),
              let ko_deserializedData = try? JSONSerialization.jsonObject(with: ko_cachedData, options: []) as? [String: Any] else {
            return nil
        }
        
        KoApp.default.ko_afConversion = ko_deserializedData
        return ko_deserializedData
    }
    
    /// 构建AF归因参数
    private func ko_buildAfAttributionParams(_ attributionData: [String: Any]?) -> [String: Any] {
        let ko_deviceInfo = ko_collectDeviceInfo()
        let ko_sdkInfo = ko_collectAfSdkInfo()
        let ko_campaignInfo = ko_extractAfCampaignInfo(attributionData)
        
        var ko_params: [String: Any] = [:]
        ko_params.merge(ko_deviceInfo) { _, new in new }
        ko_params.merge(ko_sdkInfo) { _, new in new }
        ko_params.merge(ko_campaignInfo) { _, new in new }
        
        return ko_params
    }
    
    /// 收集设备信息
    private func ko_collectDeviceInfo() -> [String: Any] {
        let ko_appContext = KoApp.default
        let ko_bundleVersion = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        
        return [
            "device-id": ko_appContext.ko_uuid,
            "userId": ko_appContext.ko_userId,
            "pkg": ko_appContext.ko_pkg,
            "ver": ko_bundleVersion
        ]
    }
    
    /// 收集AF SDK信息
    private func ko_collectAfSdkInfo() -> [String: Any] {
        return [
            "attributionSdk": "AF",
            "attributionSdkVer": AppsFlyerLib.shared().getSDKVersion()
        ]
    }
    
    /// 提取AF营销信息
    private func ko_extractAfCampaignInfo(_ data: [String: Any]?) -> [String: Any] {
        let ko_fieldMapping: [(String, String)] = [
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
        
        var ko_result: [String: Any] = [:]
        for (ko_targetKey, ko_sourceKey) in ko_fieldMapping {
            ko_result[ko_targetKey] = data?[ko_sourceKey] ?? ""
        }
        
        return ko_result
    }
    
    /// 提交归因记录
    private func ko_submitAttributionRecord(_ params: [String: Any]) {
        let ko_endpoint = KoApp.default.ko_ascribeRecordReqs
        ko_networkClient.ko_post(url: ko_endpoint, parameters: params, completion: { _ in })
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
    
    /* 原实现保留：
    func ko_ajInitialize() {
        KoApp.default.ko_ajVersion = Adjust.sdkVersion() ?? ""
        if #available(iOS 14, *) {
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
    */
    /// 初始化Adjust SDK
    func ko_ajInitialize() {
        KoApp.default.ko_ajVersion = Adjust.sdkVersion() ?? ""
        ko_requestTrackingAndInit()
    }
    
    /// 请求追踪权限并初始化
    private func ko_requestTrackingAndInit() {
        if #available(iOS 14, *) {
            Adjust.requestTrackingAuthorization { [weak self] _ in
                self?.ko_ajInit()
            }
        } else {
            ko_ajInit()
        }
    }
    
    /* 原实现保留：
    func ko_ajInit() {
        let adjustConfig = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        adjustConfig?.delegate = self
        adjustConfig?.sendInBackground = true
        Adjust.appDidLaunch(adjustConfig)
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
            self.ko_didInit = true
            for token in self.ko_eventsHasInit {
                let event = ADJEvent(eventToken: token)
                self.ko_reportEvent(event)
            }
            self.ko_eventsHasInit.removeAll()
        }
        
        if let attribution = Adjust.attribution() {
            adjustAttributionChanged(attribution)
        }
        
        NotificationCenter.default.addObserver(self, selector: #selector(ko_didBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_willResignActive), name: UIApplication.willResignActiveNotification, object: nil)
        
        Adjust.trackSubsessionStart()
    }
    */
    func ko_ajInit() {
        let ko_config = ko_createAjConfig()
        Adjust.appDidLaunch(ko_config)
        
        ko_schedulePostInitTasks()
        ko_processExistingAttribution()
        ko_registerLifecycleObservers()
        
        Adjust.trackSubsessionStart()
    }
    
    /// 创建AJ配置
    private func ko_createAjConfig() -> ADJConfig? {
        let ko_token = KoApp.default.ko_ajToken
        let ko_config = ADJConfig(appToken: ko_token, environment: ADJEnvironmentProduction)
        ko_config?.delegate = self
        ko_config?.sendInBackground = true
        return ko_config
    }
    
    /// 调度初始化后任务
    private func ko_schedulePostInitTasks() {
        let ko_delaySeconds: Double = 3
        DispatchQueue.main.asyncAfter(deadline: .now() + ko_delaySeconds) {
            self.ko_flushPendingEvents()
        }
    }
    
    /// 刷新待发送事件
    private func ko_flushPendingEvents() {
        ko_didInit = true
        
        let ko_pendingTokens = ko_eventsHasInit
        ko_eventsHasInit.removeAll()
        
        ko_pendingTokens.forEach { ko_token in
            let ko_event = ADJEvent(eventToken: ko_token)
            ko_reportEvent(ko_event)
        }
    }
    
    /// 处理现有归因
    private func ko_processExistingAttribution() {
        if let ko_existingAttribution = Adjust.attribution() {
            adjustAttributionChanged(ko_existingAttribution)
        }
    }
    
    /// 注册生命周期观察者
    private func ko_registerLifecycleObservers() {
        let ko_notificationCenter = NotificationCenter.default
        ko_notificationCenter.addObserver(self, selector: #selector(ko_didBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        ko_notificationCenter.addObserver(self, selector: #selector(ko_willResignActive), name: UIApplication.willResignActiveNotification, object: nil)
    }
    
    /* 原实现保留：
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        let event = ADJEvent(eventToken: KoApp.default.ko_ajPurchaseToken)
        event?.setRevenue(amount, currency: currency)
        ko_reportEvent(event)
    }
    */
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        let ko_purchaseToken = KoApp.default.ko_ajPurchaseToken
        let ko_purchaseEvent = ADJEvent(eventToken: ko_purchaseToken)
        ko_purchaseEvent?.setRevenue(amount, currency: currency)
        ko_reportEvent(ko_purchaseEvent)
    }
    
    /* 原实现保留：
    func ko_ajLoginEvent() {
        guard ko_didInit else {
            ko_eventsHasInit.append(KoApp.default.ko_ajLoginToken)
            return
        }
        let event = ADJEvent(eventToken: KoApp.default.ko_ajLoginToken)
        ko_reportEvent(event)
    }
    */
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
        let ko_loginToken = KoApp.default.ko_ajLoginToken
        ko_trackAjEventOrQueue(ko_loginToken)
    }
    
    /* 原实现保留：
    func ko_ajRegisterEvent() {
        guard ko_didInit else {
            ko_eventsHasInit.append(KoApp.default.ko_ajRegisterToken)
            return
        }
        let event = ADJEvent(eventToken: KoApp.default.ko_ajRegisterToken)
        ko_reportEvent(event)
    }
    */
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
        let ko_registerToken = KoApp.default.ko_ajRegisterToken
        ko_trackAjEventOrQueue(ko_registerToken)
    }
    
    /// 追踪AJ事件或加入队列
    private func ko_trackAjEventOrQueue(_ eventToken: String) {
        if ko_didInit {
            let ko_event = ADJEvent(eventToken: eventToken)
            ko_reportEvent(ko_event)
        } else {
            ko_eventsHasInit.append(eventToken)
        }
    }
    
    /* 原实现保留：
    func ko_ajCreateOrderEvent() {
        let event = ADJEvent(eventToken: KoApp.default.ko_ajCreateOrderToken)
        ko_reportEvent(event)
    }
    */
    /// 发送Adjust创建订单事件
    func ko_ajCreateOrderEvent() {
        let ko_orderToken = KoApp.default.ko_ajCreateOrderToken
        let ko_orderEvent = ADJEvent(eventToken: ko_orderToken)
        ko_reportEvent(ko_orderEvent)
    }
    
    func ko_reportEvent(_ event: ADJEvent?) {
        Adjust.trackEvent(event)
    }
    
    /// 处理应用变为活跃状态
    @objc fileprivate func ko_didBecomeActive() {
        Adjust.trackSubsessionStart()
    }
    
    /// 处理应用即将变为非活跃状态
    @objc fileprivate func ko_willResignActive() {
        Adjust.trackSubsessionEnd()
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
    
    /* 原实现保留：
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
            var map: [String : String] = [:]
            map["network"] = ko_urlEncoded(_data?.network ?? "")
            map["adgroup"] = ko_urlEncoded(_data?.adgroup ?? "")
            map["creative"] = ko_urlEncoded(_data?.creative ?? "")
            map["campaign"] = ko_urlEncoded(_data?.campaign ?? "")
            KoApp.default.ko_ajData = map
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
        var parameters: [String:Any] = [:]
        parameters["pkg"] = identifier
        parameters["ver"] =  version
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
        ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
    }
    */
    /// 处理Adjust归因数据并上报
    fileprivate func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        ko_cacheAjAttribution(data)
        
        guard ko_isAjAttributionEnabled() else { return }
        
        let ko_resolvedData = ko_loadOrUseAjAttribution(data)
        let ko_reportPayload = ko_assembleAjReportPayload(ko_resolvedData)
        ko_uploadAjAttribution(ko_reportPayload)
    }
    
    /// 缓存AJ归因数据
    private func ko_cacheAjAttribution(_ attribution: ADJAttribution?) {
        guard let ko_attrDict = attribution?.dictionary() as? [String: Any],
              let ko_jsonData = try? JSONSerialization.data(withJSONObject: ko_attrDict, options: []) else {
            return
        }
        
        UserDefaults.standard.set(ko_jsonData, forKey: "aj_data")
    }
    
    /// 判断是否启用AJ归因
    private func ko_isAjAttributionEnabled() -> Bool {
        return KoApp.default.ko_attribution_sdk != "AF"
    }
    
    /// 加载或使用AJ归因
    private func ko_loadOrUseAjAttribution(_ attribution: ADJAttribution?) -> ADJAttribution? {
        if let ko_providedAttr = attribution {
            return ko_providedAttr
        }
        
        return ko_restoreAjAttributionFromCache()
    }
    
    /// 从缓存恢复AJ归因
    private func ko_restoreAjAttributionFromCache() -> ADJAttribution? {
        guard let ko_cachedData = UserDefaults.standard.data(forKey: "aj_data"),
              let ko_dict = try? JSONSerialization.jsonObject(with: ko_cachedData, options: []) as? [String: Any] else {
            return nil
        }
        
        let ko_adid = ko_dict["adid"] as? String ?? ""
        let ko_restoredAttr = ADJAttribution.data(withJsonDict: ko_dict, adid: ko_adid)
        ko_updateAjDataMap(ko_restoredAttr)
        
        return ko_restoredAttr
    }
    
    /// 更新AJ数据映射
    private func ko_updateAjDataMap(_ attribution: ADJAttribution?) {
        guard let ko_attr = attribution else { return }
        
        var ko_dataMap: [String: String] = [:]
        ko_dataMap["network"] = ko_urlEncoded(ko_attr.network ?? "")
        ko_dataMap["adgroup"] = ko_urlEncoded(ko_attr.adgroup ?? "")
        ko_dataMap["creative"] = ko_urlEncoded(ko_attr.creative ?? "")
        ko_dataMap["campaign"] = ko_urlEncoded(ko_attr.campaign ?? "")
        
        KoApp.default.ko_ajData = ko_dataMap
    }
    
    /// 组装AJ上报载荷
    private func ko_assembleAjReportPayload(_ attribution: ADJAttribution?) -> [String: Any] {
        let ko_baseInfo = ko_gatherBaseInfo()
        let ko_ajSpecificInfo = ko_extractAjSpecificInfo(attribution)
        let ko_emptyFields = ko_generateEmptyAfFields()
        
        var ko_payload: [String: Any] = [:]
        ko_payload.merge(ko_baseInfo) { _, new in new }
        ko_payload.merge(ko_ajSpecificInfo) { _, new in new }
        ko_payload.merge(ko_emptyFields) { _, new in new }
        
        return ko_payload
    }
    
    /// 收集基础信息
    private func ko_gatherBaseInfo() -> [String: Any] {
        let ko_app = KoApp.default
        let ko_versionInfo = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        
        return [
            "pkg": ko_app.ko_pkg,
            "ver": ko_versionInfo,
            "device-id": ko_app.ko_uuid,
            "userId": ko_app.ko_userId,
            "attributionSdk": ko_app.ko_attribution_sdk,
            "attributionSdkVer": Adjust.sdkVersion() ?? ""
        ]
    }
    
    /// 提取AJ特定信息
    private func ko_extractAjSpecificInfo(_ attribution: ADJAttribution?) -> [String: Any] {
        guard let ko_attr = attribution else {
            return [
                "utmSource": "",
                "adgroupId": "",
                "adsetId": "",
                "campaignId": ""
            ]
        }
        
        return [
            "utmSource": ko_urlEncoded(ko_attr.network ?? ""),
            "adgroupId": ko_urlEncoded(ko_attr.adgroup ?? ""),
            "adsetId": ko_urlEncoded(ko_attr.creative ?? ""),
            "campaignId": ko_urlEncoded(ko_attr.campaign ?? "")
        ]
    }
    
    /// 生成空的AF字段
    private func ko_generateEmptyAfFields() -> [String: String] {
        return [
            "adset": "",
            "afStatus": "",
            "agency": "",
            "afChannel": "",
            "campaign": ""
        ]
    }
    
    /// 上传AJ归因数据
    private func ko_uploadAjAttribution(_ payload: [String: Any]) {
        let ko_uploadUrl = KoApp.default.ko_ascribeRecordReqs
        ko_networkClient.ko_post(url: ko_uploadUrl, parameters: payload, completion: { _ in })
    }
}
