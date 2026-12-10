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

/// 归因参数构建器
private class KoAttributionPayloadBuilder: NSObject {
    var ko_params: [String: Any] = [:]
    
    /// 写入基础设备信息
    func ko_writeDeviceInfo() {
        ko_params["pkg"] = KoApp.default.ko_pkg
        ko_params["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        ko_params["device-id"] = KoApp.default.ko_uuid
        ko_params["userId"] = KoApp.default.ko_userId
    }
}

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
        let initializers: [() -> Void] = [
            { [weak self] in self?.ko_fbInitialize() },
            { [weak self] in self?.ko_afInitialize() },
            { [weak self] in self?.ko_ajInitialize() }
        ]
        initializers.forEach { $0() }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        let trackers: [(Double, String) -> Void] = [
            { [weak self] a, c in self?.ko_fbTrackPurchase(amount: a, currency: c) },
            { [weak self] a, c in self?.ko_afTrackPurchase(amount: a, currency: c) },
            { [weak self] a, c in self?.ko_ajTrackPurchase(amount: a, currency: c) }
        ]
        trackers.forEach { $0(amount, currency) }
    }
    
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        return string.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
        let credentials = ko_resolveFbCredentials()
        let fbSettings = Settings.shared
        fbSettings.appID = credentials["id"] as? String ?? ""
        fbSettings.clientToken = credentials["token"] as? String ?? ""
        fbSettings.appURLSchemeSuffix = credentials["id"] as? String ?? ""
        fbSettings.displayName = ko_resolveAppDisplayName()
        fbSettings.isAutoLogAppEventsEnabled = true
        fbSettings.isAdvertiserIDCollectionEnabled = true
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        AppEvents.shared.logPurchase(amount: amount, currency: currency)
        AppEvents.shared.logEvent(AppEvents.Name("purchase_success"))
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        KoApp.default.ko_afVersion = AppsFlyerLib.shared().getSDKVersion()
        ko_configureAfInstance(AppsFlyerLib.shared())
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
        ko_cacheAfData(data)
        guard KoApp.default.ko_attribution_sdk == "AF" else { return }
        
        let resolvedData = ko_resolveAfData(data)
        let builder = KoAttributionPayloadBuilder()
        builder.ko_writeDeviceInfo()
        builder.ko_params["attributionSdk"] = "AF"
        builder.ko_params["attributionSdkVer"] = AppsFlyerLib.shared().getSDKVersion()
        
        let afKeyMapping: [(String, String)] = [
            ("utmSource", "utm_source"), ("adgroupId", "adgroup_id"),
            ("afStatus", "af_status"), ("agency", "agency"),
            ("campaign", "campaign"), ("campaignId", "campaign_id"),
            ("adset", "adset"), ("adsetId", "adset_id"),
            ("afChannel", "af_channel")
        ]
        afKeyMapping.forEach { pair in
            builder.ko_params[pair.0] = resolvedData?[pair.1] ?? ""
        }
        ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: builder.ko_params, completion: { _ in})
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
        if #available(iOS 14, *) {
            Adjust.requestTrackingAuthorization { _ in
                initBlock()
            }
        } else {
            initBlock()
        }
    }
    
    func ko_ajInit() {
        let adjustConfig = ko_buildAdjustConfig()
        Adjust.appDidLaunch(adjustConfig)
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
            self.ko_flushPendingEvents()
        }
        
        Adjust.attribution().flatMap { adjustAttributionChanged($0) }
        ko_registerLifecycleObservers()
        Adjust.trackSubsessionStart()
    }
    
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        let event = ADJEvent(eventToken: KoApp.default.ko_ajPurchaseToken)
        event?.setRevenue(amount, currency: currency)
        ko_reportEvent(event)
    }
    
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
        ko_dispatchAjEvent(KoApp.default.ko_ajLoginToken)
    }
    
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
        ko_dispatchAjEvent(KoApp.default.ko_ajRegisterToken)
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
        let fields: [(String, String?)] = [
            ("network", newAttribution.network),
            ("adgroup", newAttribution.adgroup),
            ("creative", newAttribution.creative),
            ("campaign", newAttribution.campaign)
        ]
        var map: [String: String] = [:]
        fields.forEach { pair in
            map[pair.0] = ko_urlEncoded(pair.1 ?? "")
        }
        KoApp.default.ko_ajData = map
        ko_ajHitAscribeRecordy(newAttribution)
    }
    
    /// 处理Adjust归因数据并上报
    fileprivate func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        ko_cacheAjData(data)
        guard KoApp.default.ko_attribution_sdk != "AF" else { return }
        
        let resolvedAttribution = ko_resolveAjAttribution(data)
        
        let builder = KoAttributionPayloadBuilder()
        builder.ko_writeDeviceInfo()
        builder.ko_params["attributionSdk"] = KoApp.default.ko_attribution_sdk
        builder.ko_params["attributionSdkVer"] = Adjust.sdkVersion() ?? ""
        builder.ko_params["utmSource"] = ko_urlEncoded(resolvedAttribution?.network ?? "")
        builder.ko_params["adgroupId"] = ko_urlEncoded(resolvedAttribution?.adgroup ?? "")
        builder.ko_params["adsetId"] = ko_urlEncoded(resolvedAttribution?.creative ?? "")
        builder.ko_params["campaignId"] = ko_urlEncoded(resolvedAttribution?.campaign ?? "")
        builder.ko_params["adset"] = ""
        builder.ko_params["afStatus"] = ""
        builder.ko_params["agency"] = ""
        builder.ko_params["afChannel"] = ""
        builder.ko_params["campaign"] = ""
        ko_networkClient.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: builder.ko_params, completion: { _ in})
    }
    
    // MARK: - Refactored Helpers
    
    /// 解析FB凭证
    private func ko_resolveFbCredentials() -> [String: Any] {
        var fbId = KoApp.default.ko_configFbId
        var token = KoApp.default.ko_configFbToken
        let valid = fbId.count > 0 && token.count > 0
        if !valid {
            fbId = ""
            token = ""
        }
        var result: [String: Any] = [:]
        result["id"] = fbId
        result["token"] = token
        return result
    }
    
    /// 解析应用显示名称
    private func ko_resolveAppDisplayName() -> String {
        let displayName = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String
        let bundleName = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String
        return displayName ?? (bundleName ?? "")
    }
    
    /// 配置AF实例
    private func ko_configureAfInstance(_ af: AppsFlyerLib) {
        af.appleAppID = KoApp.default.ko_appId
        af.appsFlyerDevKey = KoApp.default.ko_afKey
        af.delegate = self
        af.start()
    }
    
    /// 缓存AF归因数据到UserDefaults
    private func ko_cacheAfData(_ data: [String: Any]?) {
        guard let dic = data else { return }
        guard let serialized = try? JSONSerialization.data(withJSONObject: dic, options: []) else { return }
        UserDefaults.standard.set(serialized, forKey: "af_data")
    }
    
    /// 从缓存恢复AF归因数据
    private func ko_resolveAfData(_ data: [String: Any]?) -> [String: Any]? {
        if data != nil { return data }
        guard let cached = UserDefaults.standard.data(forKey: "af_data"),
              let dic = try? JSONSerialization.jsonObject(with: cached, options: []) as? [String: Any] else { return nil }
        KoApp.default.ko_afConversion = dic
        return dic
    }
    
    /// 构建Adjust配置
    private func ko_buildAdjustConfig() -> ADJConfig? {
        let config = ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)
        config?.delegate = self
        config?.sendInBackground = true
        return config
    }
    
    /// 刷新待发送的Adjust事件队列
    private func ko_flushPendingEvents() {
        ko_didInit = true
        let pendingTokens = Array(ko_eventsHasInit)
        ko_eventsHasInit.removeAll()
        pendingTokens.forEach { token in
            ko_reportEvent(ADJEvent(eventToken: token))
        }
    }
    
    /// 分发Adjust事件（支持延迟队列）
    private func ko_dispatchAjEvent(_ token: String) {
        guard ko_didInit else {
            ko_eventsHasInit.append(token)
            return
        }
        ko_reportEvent(ADJEvent(eventToken: token))
    }
    
    /// 注册应用生命周期观察者
    private func ko_registerLifecycleObservers() {
        NotificationCenter.default.addObserver(self, selector: #selector(ko_didBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_willResignActive), name: UIApplication.willResignActiveNotification, object: nil)
    }
    
    /// 缓存AJ归因数据到UserDefaults
    private func ko_cacheAjData(_ data: ADJAttribution?) {
        guard let dic = data?.dictionary() as? [String: Any] else { return }
        guard let serialized = try? JSONSerialization.data(withJSONObject: dic, options: []) else { return }
        UserDefaults.standard.set(serialized, forKey: "aj_data")
    }
    
    /// 从缓存恢复AJ归因数据
    private func ko_resolveAjAttribution(_ data: ADJAttribution?) -> ADJAttribution? {
        if data != nil { return data }
        guard let cached = UserDefaults.standard.data(forKey: "aj_data"),
              let dic = try? JSONSerialization.jsonObject(with: cached, options: []) as? [String: Any] else { return nil }
        let adid = dic["adid"] as? String ?? ""
        let restored = ADJAttribution.data(withJsonDict: dic, adid: adid)
        var map: [String: String] = [:]
        map["network"] = ko_urlEncoded(restored?.network ?? "")
        map["adgroup"] = ko_urlEncoded(restored?.adgroup ?? "")
        map["creative"] = ko_urlEncoded(restored?.creative ?? "")
        map["campaign"] = ko_urlEncoded(restored?.campaign ?? "")
        KoApp.default.ko_ajData = map
        return restored
    }
}
