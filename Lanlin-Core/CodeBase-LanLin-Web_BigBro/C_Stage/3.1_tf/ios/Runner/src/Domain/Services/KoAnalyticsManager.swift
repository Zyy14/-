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
    
    private lazy var ko_platformInitializers: [() -> Void] = {
        return [
            { [weak self] in self?.ko_fbInitialize() },
            { [weak self] in self?.ko_afInitialize() },
            { [weak self] in self?.ko_ajInitialize() }
        ]
    }()
    
    private lazy var ko_purchaseTrackers: [(Double, String) -> Void] = {
        return [
            { [weak self] amt, cur in self?.ko_fbTrackPurchase(amount: amt, currency: cur) },
            { [weak self] amt, cur in self?.ko_afTrackPurchase(amount: amt, currency: cur) },
            { [weak self] amt, cur in self?.ko_ajTrackPurchase(amount: amt, currency: cur) }
        ]
    }()
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /// 注册初始化所有分析平台
    func ko_register() {
        ko_platformInitializers.forEach { initializer in
            initializer()
        }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        ko_purchaseTrackers.forEach { tracker in
            tracker(amount, currency)
        }
    }
    
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        guard let encoded = string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) else {
            return ""
        }
        return encoded
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
        let credentials = ko_resolveFbCredentials()
        ko_configureFbSettings(credentials)
        ko_finalizeFbInitialization()
    }
    
    /// 解析FB凭证
    private func ko_resolveFbCredentials() -> [String: String] {
        var result: [String: String] = [:]
        let rawId = KoApp.default.ko_configFbId
        let rawToken = KoApp.default.ko_configFbToken
        let isValid = rawId.count > 0 && rawToken.count > 0
        result["id"] = isValid ? rawId : ""
        result["token"] = isValid ? rawToken : ""
        return result
    }
    
    /// 配置FB设置
    private func ko_configureFbSettings(_ credentials: [String: String]) {
        let fbId = credentials["id"] ?? ""
        let fbToken = credentials["token"] ?? ""
        Settings.shared.appID = fbId
        Settings.shared.clientToken = fbToken
        Settings.shared.appURLSchemeSuffix = fbId
        let displayKey = "CFBundleDisplayName"
        let nameKey = "CFBundleName"
        let bundleInfo = Bundle.main.infoDictionary
        let displayName = (bundleInfo?[displayKey] as? String) ?? (bundleInfo?[nameKey] as? String) ?? ""
        Settings.shared.displayName = displayName
        Settings.shared.isAutoLogAppEventsEnabled = true
        Settings.shared.isAdvertiserIDCollectionEnabled = true
    }
    
    /// 完成FB初始化
    private func ko_finalizeFbInitialization() {
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        let eventManager = AppEvents.shared
        eventManager.logPurchase(amount: amount, currency: currency)
        let successEventName = AppEvents.Name("purchase_success")
        eventManager.logEvent(successEventName)
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        let afInstance = AppsFlyerLib.shared()
        KoApp.default.ko_afVersion = afInstance.getSDKVersion()
        ko_configureAfInstance(afInstance)
    }
    
    /// 配置AF实例
    private func ko_configureAfInstance(_ instance: AppsFlyerLib) {
        instance.appleAppID = KoApp.default.ko_appId
        instance.appsFlyerDevKey = KoApp.default.ko_afKey
        instance.delegate = self
        instance.start()
    }
    
    /// 向AppsFlyer跟踪购买事件
    func ko_afTrackPurchase(amount: Double, currency: String) {
        var eventValues: [String: Any] = [:]
        eventValues["af_revenue"] = amount
        eventValues["af_price"] = amount
        eventValues["af_currency"] = currency
        AppsFlyerLib.shared().logEvent("af_purchase", withValues: eventValues)
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        ko_persistAfData(data)
        guard ko_shouldProcessAfAttribution() else { return }
        let resolvedData = ko_resolveAfStoredData(data)
        let parameters = ko_buildAfAttributionParams(resolvedData)
        ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
    }
    
    /// 持久化AF数据
    private func ko_persistAfData(_ data: [String: Any]?) {
        guard let dic = data else { return }
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dic, options: []) else { return }
        UserDefaults.standard.set(jsonData, forKey: "af_data")
    }
    
    /// 检查是否应处理AF归因
    private func ko_shouldProcessAfAttribution() -> Bool {
        return KoApp.default.ko_attribution_sdk == "AF"
    }
    
    /// 解析AF存储数据
    private func ko_resolveAfStoredData(_ original: [String: Any]?) -> [String: Any]? {
        if original != nil { return original }
        guard let storedData = UserDefaults.standard.data(forKey: "af_data") else { return nil }
        guard let dic = try? JSONSerialization.jsonObject(with: storedData, options: []) as? [String: Any] else { return nil }
        KoApp.default.ko_afConversion = dic
        return dic
    }
    
    /// 构建AF归因参数
    private func ko_buildAfAttributionParams(_ data: [String: Any]?) -> [String: Any] {
        var parameters: [String: Any] = [:]
        parameters["attributionSdk"] = "AF"
        parameters["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
        parameters["pkg"] = KoApp.default.ko_pkg
        parameters["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        parameters["device-id"] = KoApp.default.ko_uuid
        parameters["userId"] = KoApp.default.ko_userId
        let keyMappings: [(String, String)] = [
            ("utmSource", "utm_source"), ("adgroupId", "adgroup_id"), ("afStatus", "af_status"),
            ("agency", "agency"), ("campaign", "campaign"), ("campaignId", "campaign_id"),
            ("adset", "adset"), ("adsetId", "adset_id"), ("afChannel", "af_channel")
        ]
        keyMappings.forEach { paramKey, dataKey in
            parameters[paramKey] = data?[dataKey] ?? ""
        }
        return parameters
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
        ko_requestTrackingAndInit()
    }
    
    /// 请求追踪授权并初始化
    private func ko_requestTrackingAndInit() {
        let initBlock: () -> Void = { [weak self] in
            self?.ko_ajInit()
        }
        if #available(iOS 14, *) {
            Adjust.requestTrackingAuthorization { _ in
                initBlock()
            }
        } else {
            initBlock()
        }
    }
    
    func ko_ajInit() {
        let config = ko_createAdjustConfig()
        Adjust.appDidLaunch(config)
        ko_scheduleDelayedEventFlush()
        ko_processExistingAttribution()
        ko_registerLifecycleObservers()
        Adjust.trackSubsessionStart()
    }
    
    /// 创建Adjust配置
    private func ko_createAdjustConfig() -> ADJConfig? {
        let config = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        config?.delegate = self
        config?.sendInBackground = true
        return config
    }
    
    /// 延迟事件刷新调度
    private func ko_scheduleDelayedEventFlush() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            guard let self = self else { return }
            self.ko_didInit = true
            self.ko_eventsHasInit.forEach { token in
                let event = ADJEvent(eventToken: token)
                self.ko_reportEvent(event)
            }
            self.ko_eventsHasInit.removeAll()
        }
    }
    
    /// 处理已存在的归因
    private func ko_processExistingAttribution() {
        guard let attribution = Adjust.attribution() else { return }
        adjustAttributionChanged(attribution)
    }
    
    /// 注册生命周期观察者
    private func ko_registerLifecycleObservers() {
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(ko_didBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_willResignActive), name: UIApplication.willResignActiveNotification, object: nil)
    }
    
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        let purchaseEvent = ADJEvent(eventToken: KoApp.default.ko_ajPurchaseToken)
        purchaseEvent?.setRevenue(amount, currency: currency)
        ko_reportEvent(purchaseEvent)
    }
    
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
        ko_dispatchAjEvent(KoApp.default.ko_ajLoginToken)
    }
    
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
        ko_dispatchAjEvent(KoApp.default.ko_ajRegisterToken)
    }
    
    /// 统一分发AJ事件
    private func ko_dispatchAjEvent(_ token: String) {
        guard ko_didInit else {
            ko_eventsHasInit.append(token)
            return
        }
        let event = ADJEvent(eventToken: token)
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
        guard ko_shouldProcessAjAttribution() else { return }
        let resolvedData = ko_resolveAjStoredData(data)
        ko_updateAjDataMap(resolvedData)
        let parameters = ko_buildAjAttributionParams(resolvedData)
        ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in})
    }
    
    /// 持久化AJ数据
    private func ko_persistAjData(_ data: ADJAttribution?) {
        guard let dic = data?.dictionary() as? [String: Any] else { return }
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dic, options: []) else { return }
        UserDefaults.standard.set(jsonData, forKey: "aj_data")
    }
    
    /// 检查是否应处理AJ归因
    private func ko_shouldProcessAjAttribution() -> Bool {
        return KoApp.default.ko_attribution_sdk != "AF"
    }
    
    /// 解析AJ存储数据
    private func ko_resolveAjStoredData(_ original: ADJAttribution?) -> ADJAttribution? {
        if original != nil { return original }
        guard let storedData = UserDefaults.standard.data(forKey: "aj_data") else { return nil }
        guard let dic = try? JSONSerialization.jsonObject(with: storedData, options: []) as? [String: Any] else { return nil }
        let adid = dic["adid"] as? String ?? ""
        return ADJAttribution.data(withJsonDict: dic, adid: adid)
    }
    
    /// 更新AJ数据映射
    private func ko_updateAjDataMap(_ data: ADJAttribution?) {
        guard data != nil else { return }
        var map: [String: String] = [:]
        map["network"] = ko_urlEncoded(data?.network ?? "")
        map["adgroup"] = ko_urlEncoded(data?.adgroup ?? "")
        map["creative"] = ko_urlEncoded(data?.creative ?? "")
        map["campaign"] = ko_urlEncoded(data?.campaign ?? "")
        KoApp.default.ko_ajData = map
    }
    
    /// 构建AJ归因参数
    private func ko_buildAjAttributionParams(_ data: ADJAttribution?) -> [String: Any] {
        var parameters: [String: Any] = [:]
        parameters["pkg"] = KoApp.default.ko_pkg
        parameters["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        parameters["device-id"] = KoApp.default.ko_uuid
        parameters["userId"] = KoApp.default.ko_userId
        parameters["utmSource"] = ko_urlEncoded(data?.network ?? "")
        parameters["adgroupId"] = ko_urlEncoded(data?.adgroup ?? "")
        parameters["adsetId"] = ko_urlEncoded(data?.creative ?? "")
        parameters["campaignId"] = ko_urlEncoded(data?.campaign ?? "")
        parameters["attributionSdk"] = KoApp.default.ko_attribution_sdk
        parameters["attributionSdkVer"] = Adjust.sdkVersion() ?? ""
        ["adset", "afStatus", "agency", "afChannel", "campaign"].forEach { key in
            parameters[key] = ""
        }
        return parameters
    }
}
