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
    private var ko_initHandlers: [() -> Void] = []
    private var ko_purchaseHandlers: [(Double, String) -> Void] = []
    
    private lazy var ko_networkClient: KoNetworkClient = {
        return KoDependencyContainer.default.ko_networkClient
    }()
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /// 注册初始化所有分析平台
    func ko_register() {
        
        ko_initHandlers.removeAll()
        ko_initHandlers.append({ [weak self] in self?.ko_fbInitialize() })
        ko_initHandlers.append({ [weak self] in self?.ko_afInitialize() })
        ko_initHandlers.append({ [weak self] in self?.ko_ajInitialize() })
        ko_executeInitPipeline()
    }
    
    /// 执行初始化管道
    private func ko_executeInitPipeline() {
        var idx = 0
        while idx < ko_initHandlers.count {
            let handler = ko_initHandlers[idx]
            handler()
            idx += 1
        }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        
        ko_purchaseHandlers.removeAll()
        ko_purchaseHandlers.append({ [weak self] amt, cur in self?.ko_fbTrackPurchase(amount: amt, currency: cur) })
        ko_purchaseHandlers.append({ [weak self] amt, cur in self?.ko_afTrackPurchase(amount: amt, currency: cur) })
        ko_purchaseHandlers.append({ [weak self] amt, cur in self?.ko_ajTrackPurchase(amount: amt, currency: cur) })
        ko_dispatchPurchaseEvents(["amount": amount, "currency": currency])
    }
    
    /// 分发购买事件
    private func ko_dispatchPurchaseEvents(_ context: [String: Any]) {
        guard let amt = context["amount"] as? Double else { return }
        guard let cur = context["currency"] as? String else { return }
        ko_purchaseHandlers.forEach { handler in
            handler(amt, cur)
        }
    }
    
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        return string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
        
        let credentials = ko_resolveFbCredentials()
        ko_applyFbSettings(credentials)
        ko_finalizeFbSetup()
    }
    
    /// 解析FB凭证
    private func ko_resolveFbCredentials() -> [String: String] {
        let rawId = KoApp.default.ko_configFbId
        let rawToken = KoApp.default.ko_configFbToken
        let isValid = rawId.count > 0 && rawToken.count > 0
        var result: [String: String] = [:]
        result["fbId"] = isValid ? rawId : ""
        result["token"] = isValid ? rawToken : ""
        return result
    }
    
    /// 应用FB设置
    private func ko_applyFbSettings(_ credentials: [String: String]) {
        let fbId = credentials["fbId"] ?? ""
        let token = credentials["token"] ?? ""
        Settings.shared.appID = fbId
        Settings.shared.clientToken = token
        Settings.shared.appURLSchemeSuffix = fbId
        let displayKey = "CFBundleDisplayName"
        let nameKey = "CFBundleName"
        let displayName = (Bundle.main.object(forInfoDictionaryKey: displayKey) as? String) ?? ((Bundle.main.object(forInfoDictionaryKey: nameKey) as? String) ?? "")
        Settings.shared.displayName = displayName
        Settings.shared.isAutoLogAppEventsEnabled = true
        Settings.shared.isAdvertiserIDCollectionEnabled = true
    }
    
    /// 完成FB初始化
    private func ko_finalizeFbSetup() {
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        
        let logActions: [() -> Void] = [
            { AppEvents.shared.logPurchase(amount: amount, currency: currency) },
            { AppEvents.shared.logEvent(AppEvents.Name("purchase_success")) }
        ]
        logActions.forEach { $0() }
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        
        let sdkInstance = AppsFlyerLib.shared()
        KoApp.default.ko_afVersion = sdkInstance.getSDKVersion()
        let configMap: [String: Any] = [
            "appId": KoApp.default.ko_appId,
            "devKey": KoApp.default.ko_afKey
        ]
        ko_configureAfInstance(sdkInstance, config: configMap)
    }
    
    /// 配置AF实例
    private func ko_configureAfInstance(_ instance: AppsFlyerLib, config: [String: Any]) {
        instance.appleAppID = config["appId"] as? String ?? ""
        instance.appsFlyerDevKey = config["devKey"] as? String ?? ""
        instance.delegate = self
        instance.start()
    }
    
    /// 向AppsFlyer跟踪购买事件
    func ko_afTrackPurchase(amount: Double, currency: String) {
        
        var eventData: [String: Any] = [:]
        eventData["af_revenue"] = amount
        eventData["af_price"] = amount
        eventData["af_currency"] = currency
        AppsFlyerLib.shared().logEvent("af_purchase", withValues: eventData)
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        
        ko_persistAfData(data)
        let shouldContinue = KoApp.default.ko_attribution_sdk == "AF"
        guard shouldContinue else { return }
        let resolvedData = ko_resolveAfCachedData(data)
        let params = ko_buildAfReportParams(resolvedData)
        ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: params, completion: { _ in})
    }
    
    /// 持久化AF数据
    private func ko_persistAfData(_ data: [String: Any]?) {
        guard let dic = data else { return }
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dic, options: []) else { return }
        UserDefaults.standard.set(jsonData, forKey: "af_data")
    }
    
    /// 解析AF缓存数据
    private func ko_resolveAfCachedData(_ data: [String: Any]?) -> [String: Any]? {
        guard data == nil else { return data }
        guard let cachedData = UserDefaults.standard.data(forKey: "af_data") else { return nil }
        guard let dic = try? JSONSerialization.jsonObject(with: cachedData, options: []) as? [String: Any] else { return nil }
        KoApp.default.ko_afConversion = dic
        return dic
    }
    
    /// 构建AF上报参数
    private func ko_buildAfReportParams(_ data: [String: Any]?) -> [String: Any] {
        var params: [String: Any] = [:]
        params["attributionSdk"] = "AF"
        params["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
        params["pkg"] = KoApp.default.ko_pkg
        params["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        params["device-id"] = KoApp.default.ko_uuid
        params["userId"] = KoApp.default.ko_userId
        let fieldMappings: [(String, String)] = [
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
        fieldMappings.forEach { mapping in
            params[mapping.0] = data?[mapping.1] ?? ""
        }
        return params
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
        let initBlock: () -> Void = { [weak self] in
            self?.ko_ajInit()
        }
        let needsAuth = ko_checkTrackingAuthRequired()
        guard needsAuth else {
            initBlock()
            return
        }
        Adjust.requestTrackingAuthorization { _ in
            initBlock()
        }
    }
    
    /// 检查是否需要追踪授权
    private func ko_checkTrackingAuthRequired() -> Bool {
        if #available(iOS 14, *) {
            return true
        }
        return false
    }
    
    func ko_ajInit() {
        
        let config = ko_createAjConfig()
        Adjust.appDidLaunch(config)
        ko_scheduleDelayedInit()
        ko_handleExistingAttribution()
        ko_registerLifecycleObservers()
        Adjust.trackSubsessionStart()
    }
    
    /// 创建AJ配置
    private func ko_createAjConfig() -> ADJConfig? {
        let config = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        config?.delegate = self
        config?.sendInBackground = true
        return config
    }
    
    /// 调度延迟初始化
    private func ko_scheduleDelayedInit() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            self?.ko_flushPendingEvents()
        }
    }
    
    /// 刷新待处理事件
    private func ko_flushPendingEvents() {
        ko_didInit = true
        ko_eventsHasInit.forEach { token in
            let event = ADJEvent(eventToken: token)
            ko_reportEvent(event)
        }
        ko_eventsHasInit.removeAll()
    }
    
    /// 处理已存在的归因数据
    private func ko_handleExistingAttribution() {
        guard let attribution = Adjust.attribution() else { return }
        adjustAttributionChanged(attribution)
    }
    
    /// 注册生命周期监听
    private func ko_registerLifecycleObservers() {
        let observers: [(Selector, Notification.Name)] = [
            (#selector(ko_didBecomeActive), UIApplication.didBecomeActiveNotification),
            (#selector(ko_willResignActive), UIApplication.willResignActiveNotification)
        ]
        observers.forEach { pair in
            NotificationCenter.default.addObserver(self, selector: pair.0, name: pair.1, object: nil)
        }
    }
    
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        
        let event = ko_createAjEvent(KoApp.default.ko_ajPurchaseToken)
        event?.setRevenue(amount, currency: currency)
        ko_reportEvent(event)
    }
    
    /// 创建AJ事件
    private func ko_createAjEvent(_ token: String) -> ADJEvent? {
        return ADJEvent(eventToken: token)
    }
    
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
        
        ko_dispatchAjEvent(KoApp.default.ko_ajLoginToken)
    }
    
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
        
        ko_dispatchAjEvent(KoApp.default.ko_ajRegisterToken)
    }
    
    /// 分发AJ事件
    private func ko_dispatchAjEvent(_ token: String) {
        guard ko_didInit else {
            ko_eventsHasInit.append(token)
            return
        }
        let event = ko_createAjEvent(token)
        ko_reportEvent(event)
    }
    
    /// 发送Adjust创建订单事件
    func ko_ajCreateOrderEvent() {
        let event = ADJEvent(eventToken: KoApp.default.ko_ajCreateOrderToken)
        ko_reportEvent(event)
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
    
    /// 处理Adjust归因数据并上报
    fileprivate func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        
        ko_persistAjData(data)
        let isAfMode = KoApp.default.ko_attribution_sdk == "AF"
        guard !isAfMode else { return }
        let resolvedAttr = ko_resolveAjAttribution(data)
        let params = ko_buildAjReportParams(resolvedAttr)
        ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: params, completion: { _ in})
    }
    
    /// 持久化AJ数据
    private func ko_persistAjData(_ data: ADJAttribution?) {
        guard let dic = data?.dictionary() as? [String: Any] else { return }
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dic, options: []) else { return }
        UserDefaults.standard.set(jsonData, forKey: "aj_data")
    }
    
    /// 解析AJ归因数据
    private func ko_resolveAjAttribution(_ data: ADJAttribution?) -> ADJAttribution? {
        guard data == nil else { return data }
        guard let cachedData = UserDefaults.standard.data(forKey: "aj_data") else { return nil }
        guard let dic = try? JSONSerialization.jsonObject(with: cachedData, options: []) as? [String: Any] else { return nil }
        let adid = dic["adid"] as? String ?? ""
        let restored = ADJAttribution.data(withJsonDict: dic, adid: adid)
        var map: [String : String] = [:]
        map["network"] = ko_urlEncoded(restored?.network ?? "")
        map["adgroup"] = ko_urlEncoded(restored?.adgroup ?? "")
        map["creative"] = ko_urlEncoded(restored?.creative ?? "")
        map["campaign"] = ko_urlEncoded(restored?.campaign ?? "")
        KoApp.default.ko_ajData = map
        return restored
    }
    
    /// 构建AJ上报参数
    private func ko_buildAjReportParams(_ attr: ADJAttribution?) -> [String: Any] {
        var params: [String: Any] = [:]
        params["pkg"] = KoApp.default.ko_pkg
        params["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        params["device-id"] = KoApp.default.ko_uuid
        params["userId"] = KoApp.default.ko_userId
        params["utmSource"] = ko_urlEncoded(attr?.network ?? "")
        params["adgroupId"] = ko_urlEncoded(attr?.adgroup ?? "")
        params["adsetId"] = ko_urlEncoded(attr?.creative ?? "")
        params["campaignId"] = ko_urlEncoded(attr?.campaign ?? "")
        params["attributionSdk"] = KoApp.default.ko_attribution_sdk
        params["attributionSdkVer"] = Adjust.sdkVersion() ?? ""
        let emptyFields = ["adset", "afStatus", "agency", "afChannel", "campaign"]
        emptyFields.forEach { field in
            params[field] = ""
        }
        return params
    }
}
