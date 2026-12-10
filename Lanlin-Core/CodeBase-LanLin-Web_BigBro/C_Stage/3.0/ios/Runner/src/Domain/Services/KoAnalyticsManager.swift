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
    
    private let ko_attributionReporter = KoAttributionReporter()
    
    private lazy var ko_networkClient: KoNetworkClient = {
        return KoDependencyContainer.default.ko_networkClient
    }()
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /// 注册初始化所有分析平台
    func ko_register() {
        let initCommands = ko_buildInitializationCommands()
        ko_executeInitCommands(commands: initCommands)
    }
    
    /// Build initialization commands
    private func ko_buildInitializationCommands() -> [(name: String, action: () -> Void)] {
        var commandList: [(name: String, action: () -> Void)] = []
        commandList.append((name: "fb", action: { [weak self] in self?.ko_fbInitialize() }))
        commandList.append((name: "af", action: { [weak self] in self?.ko_afInitialize() }))
        commandList.append((name: "aj", action: { [weak self] in self?.ko_ajInitialize() }))
        return commandList
    }
    
    /// Execute initialization commands
    private func ko_executeInitCommands(commands: [(name: String, action: () -> Void)]) {
        for commandItem in commands {
            commandItem.action()
        }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        let purchaseData = (amount: amount, currency: currency)
        let trackCommands = ko_buildPurchaseTrackCommands(data: purchaseData)
        ko_executePurchaseCommands(commands: trackCommands)
    }
    
    /// Build purchase track commands
    private func ko_buildPurchaseTrackCommands(data: (amount: Double, currency: String)) -> [() -> Void] {
        var commandList: [() -> Void] = []
        commandList.append({ [weak self] in self?.ko_fbTrackPurchase(amount: data.amount, currency: data.currency) })
        commandList.append({ [weak self] in self?.ko_afTrackPurchase(amount: data.amount, currency: data.currency) })
        commandList.append({ [weak self] in self?.ko_ajTrackPurchase(amount: data.amount, currency: data.currency) })
        return commandList
    }
    
    /// Execute purchase commands
    private func ko_executePurchaseCommands(commands: [() -> Void]) {
        for command in commands {
            command()
        }
    }
    
    /// URL编码工具方法
    fileprivate func ko_urlEncoded(_ string: String) -> String {
        let allowedSet = CharacterSet.urlQueryAllowed
        let encoded = string.addingPercentEncoding(withAllowedCharacters: allowedSet)
        if encoded != nil {
            return encoded!
        }
        return ""
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    
    func ko_fbInitialize() {
        let credentials = ko_validateAndPrepareFBCredentials()
        ko_applyFBSettings(credentials: credentials)
        ko_finalizeFBInitialization()
    }
    
    /// Validate and prepare FB credentials
    private func ko_validateAndPrepareFBCredentials() -> (appId: String, token: String) {
        let rawAppId = KoApp.default.ko_configFbId
        let rawToken = KoApp.default.ko_configFbToken
        
        let appIdValid = (rawAppId.count > 0)
        let tokenValid = (rawToken.count > 0)
        
        if appIdValid && tokenValid {
            return (appId: rawAppId, token: rawToken)
        }
        
        return (appId: "", token: "")
    }
    
    /// Apply FB settings
    private func ko_applyFBSettings(credentials: (appId: String, token: String)) {
        let settingsInstance = Settings.shared
        settingsInstance.appID = credentials.appId
        settingsInstance.clientToken = credentials.token
        settingsInstance.appURLSchemeSuffix = credentials.appId
        
        let displayName = ko_extractAppDisplayName()
        settingsInstance.displayName = displayName
        
        settingsInstance.isAutoLogAppEventsEnabled = true
        settingsInstance.isAdvertiserIDCollectionEnabled = true
    }
    
    /// Extract app display name
    private func ko_extractAppDisplayName() -> String {
        let bundleInfo = Bundle.main
        let displayNameValue = bundleInfo.object(forInfoDictionaryKey: "CFBundleDisplayName")
        
        if let displayName = displayNameValue as? String {
            return displayName
        }
        
        let bundleNameValue = bundleInfo.object(forInfoDictionaryKey: "CFBundleName")
        if let bundleName = bundleNameValue as? String {
            return bundleName
        }
        
        return ""
    }
    
    /// Finalize FB initialization
    private func ko_finalizeFBInitialization() {
        AppEvents.shared.flush()
        ApplicationDelegate.shared.initializeSDK()
    }

    /// 向Facebook跟踪购买事件
    
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        let eventLogger = AppEvents.shared
        eventLogger.logPurchase(amount: amount, currency: currency)
        
        let successEventName = AppEvents.Name("purchase_success")
        eventLogger.logEvent(successEventName)
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        let afInstance = AppsFlyerLib.shared()
        let versionInfo = afInstance.getSDKVersion()
        KoApp.default.ko_afVersion = versionInfo
        
        ko_configureAFInstance(instance: afInstance)
        afInstance.start()
    }
    
    /// Configure AF instance
    private func ko_configureAFInstance(instance: AppsFlyerLib) {
        let appId = KoApp.default.ko_appId
        let devKey = KoApp.default.ko_afKey
        
        instance.appleAppID = appId
        instance.appsFlyerDevKey = devKey
        instance.delegate = self
    }
    
    /// 向AppsFlyer跟踪购买事件
    
    func ko_afTrackPurchase(amount: Double, currency: String) {
        let eventValues = ko_buildAFPurchaseEventValues(amount: amount, currency: currency)
        let afInstance = AppsFlyerLib.shared()
        afInstance.logEvent("af_purchase", withValues: eventValues)
    }
    
    /// Build AF purchase event values
    private func ko_buildAFPurchaseEventValues(amount: Double, currency: String) -> [String: Any] {
        var valueMap: [String: Any] = [:]
        valueMap["af_revenue"] = amount
        valueMap["af_price"] = amount
        valueMap["af_currency"] = currency
        return valueMap
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        ko_attributionReporter.ko_reportAFAttribution(data: data)
    }
    
    
    public func onConversionDataSuccess(_ conversionInfo: [AnyHashable : Any]) {
        let conversionData = conversionInfo as? [String : Any]
        if conversionData == nil {
            return
        }
        
        ko_processAFConversionData(payload: conversionData!)
    }
    
    /// Process AF conversion data
    private func ko_processAFConversionData(payload: [String: Any]) {
        KoApp.default.ko_afConversion = payload
        ko_afHitAscribeRecordy(payload)
        
        let callback = KoApp.default.ko_onAfConversion
        if callback != nil {
            callback!()
        }
        
        ko_handleInviteCodeIfPresent(payload: payload)
    }
    
    /// Handle invite code if present
    private func ko_handleInviteCodeIfPresent(payload: [String: Any]) {
        let inviteCodeValue = payload["invite_code"]
        if inviteCodeValue == nil {
            return
        }
        
        let code = inviteCodeValue as? String
        if code == nil {
            return
        }
        
        let codeLength = code!.count
        if codeLength > 0 {
            let notificationName = Notification.Name(rawValue: "GetInviteCode")
            let userInfo: [String: Any] = ["code": code!]
            NotificationCenter.default.post(name: notificationName, object: nil, userInfo: userInfo)
        }
    }
    
    public func onConversionDataFail(_ error: Error) {}
    
    // MARK: - AJ
    
    /// 初始化Adjust SDK
    func ko_ajInitialize() {
        let versionInfo = Adjust.sdkVersion() ?? ""
        KoApp.default.ko_ajVersion = versionInfo
        
        let initStrategy = ko_selectAJInitStrategy()
        initStrategy()
    }
    
    /// Select AJ initialization strategy
    private func ko_selectAJInitStrategy() -> (() -> Void) {
        if #available(iOS 14, *) {
            return { [weak self] in
                Adjust.requestTrackingAuthorization { [weak self] status in
                    guard let self = self else {
                        return
                    }
                    self.ko_ajInit()
                }
            }
        } else {
            return { [weak self] in
                self?.ko_ajInit()
            }
        }
    }
    
    func ko_ajInit() {
        let config = ko_createAJConfig()
        Adjust.appDidLaunch(config)
        
        ko_scheduleDelayedEventProcessing()
        ko_processExistingAttribution()
        ko_registerLifecycleObservers()
        
        Adjust.trackSubsessionStart()
    }
    
    /// Create AJ config
    private func ko_createAJConfig() -> ADJConfig? {
        let appToken = KoApp.default.ko_ajToken
        let config = ADJConfig(appToken: appToken, environment: ADJEnvironmentProduction)
        config?.delegate = self
        config?.sendInBackground = true
        return config
    }
    
    /// Schedule delayed event processing
    private func ko_scheduleDelayedEventProcessing() {
        let delayTime = DispatchTime.now() + 3
        DispatchQueue.main.asyncAfter(deadline: delayTime) { [weak self] in
            guard let self = self else {
                return
            }
            self.ko_processQueuedEvents()
        }
    }
    
    /// Process queued events
    private func ko_processQueuedEvents() {
        ko_didInit = true
        
        for eventToken in ko_eventsHasInit {
            let event = ADJEvent(eventToken: eventToken)
            ko_reportEvent(event)
        }
        
        ko_eventsHasInit.removeAll()
    }
    
    /// Process existing attribution
    private func ko_processExistingAttribution() {
        let existingAttribution = Adjust.attribution()
        if existingAttribution != nil {
            adjustAttributionChanged(existingAttribution)
        }
    }
    
    /// Register lifecycle observers
    private func ko_registerLifecycleObservers() {
        let notificationCenter = NotificationCenter.default
        notificationCenter.addObserver(self, selector: #selector(ko_didBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        notificationCenter.addObserver(self, selector: #selector(ko_willResignActive), name: UIApplication.willResignActiveNotification, object: nil)
    }
    
    /// 向Adjust跟踪购买事件
    
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        let purchaseEvent = ko_buildAJPurchaseEvent(amount: amount, currency: currency)
        ko_reportEvent(purchaseEvent)
    }
    
    /// Build AJ purchase event
    private func ko_buildAJPurchaseEvent(amount: Double, currency: String) -> ADJEvent? {
        let token = KoApp.default.ko_ajPurchaseToken
        let event = ADJEvent(eventToken: token)
        event?.setRevenue(amount, currency: currency)
        return event
    }
    
    /// 发送Adjust登录事件
    
    func ko_ajLoginEvent() {
        let eventToken = KoApp.default.ko_ajLoginToken
        ko_dispatchAJEvent(token: eventToken)
    }
    
    /// Dispatch AJ event with init check
    private func ko_dispatchAJEvent(token: String) {
        let initStatus = ko_didInit
        
        if !initStatus {
            ko_eventsHasInit.append(token)
            return
        }
        
        let event = ADJEvent(eventToken: token)
        ko_reportEvent(event)
    }
    
    /// 发送Adjust注册事件
    
    func ko_ajRegisterEvent() {
        let eventToken = KoApp.default.ko_ajRegisterToken
        ko_dispatchAJEvent(token: eventToken)
    }
    
    /// 发送Adjust创建订单事件
    
    func ko_ajCreateOrderEvent() {
        let eventToken = KoApp.default.ko_ajCreateOrderToken
        let event = ADJEvent(eventToken: eventToken)
        ko_reportEvent(event)
    }
    
    
    func ko_reportEvent(_ event: ADJEvent?) {
        if event != nil {
            Adjust.trackEvent(event)
        }
    }
    
    /// 处理应用变为活跃状态
    
    @objc fileprivate func ko_didBecomeActive() {
        let adjustSDK = Adjust.self
        adjustSDK.trackSubsessionStart()
    }
    
    /// 处理应用即将变为非活跃状态
    
    @objc fileprivate func ko_willResignActive() {
        let adjustSDK = Adjust.self
        adjustSDK.trackSubsessionEnd()
    }
    
    
    public func adjustAttributionChanged(_ attribution: ADJAttribution?) {
        if attribution == nil {
            return
        }
        
        let validAttribution = attribution!
        let attributionMap = ko_buildAttributionMap(from: validAttribution)
        KoApp.default.ko_ajData = attributionMap
        
        ko_ajHitAscribeRecordy(validAttribution)
    }
    
    /// Build attribution map from AJ attribution
    private func ko_buildAttributionMap(from attribution: ADJAttribution) -> [String: String] {
        var dataMap: [String: String] = [:]
        dataMap["network"] = ko_urlEncoded(attribution.network ?? "")
        dataMap["adgroup"] = ko_urlEncoded(attribution.adgroup ?? "")
        dataMap["creative"] = ko_urlEncoded(attribution.creative ?? "")
        dataMap["campaign"] = ko_urlEncoded(attribution.campaign ?? "")
        return dataMap
    }
    
    /// 处理Adjust归因数据并上报
    fileprivate func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        ko_attributionReporter.ko_reportAJAttribution(data: data)
    }
}
