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
    
    var ko_networkClient: KoNetworkClient {
        return [KoDependencyContainer.default].compactMap { $0.ko_networkClient }.first!
    }
    
    private lazy var ko_attributionHandler: KoAnalyticsManagerAttributionHandler = {
        return KoAnalyticsManagerAttributionHandler(analyticsManager: self)
    }()
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    /// 注册初始化所有分析平台
    func ko_register() {
        [ko_fbInitialize, ko_afInitialize, ko_ajInitialize].forEach { $0() }
    }
    
    /// 跟踪购买事件到所有分析平台
    func ko_trackPurchase(amount: Double, currency: String) {
        [(amount, currency)].forEach { params in
            [self.ko_fbTrackPurchase, self.ko_afTrackPurchase, self.ko_ajTrackPurchase].forEach { $0(params.0, params.1) }
        }
    }
    
    /// URL编码工具方法
    public func ko_urlEncoded(_ string: String) -> String {
        return [string].compactMap { $0.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) }.first ?? ""
    }
    
    //MARK: - FB
    
    /// 初始化Facebook SDK
    func ko_fbInitialize() {
        let configs = [(KoApp.default.ko_configFbId, KoApp.default.ko_configFbToken)]
            .map { pair -> (String, String) in
                return [pair.0.count, pair.1.count].contains(where: { $0 <= 0 }) ? ("", "") : pair
            }.first!
        
        let displayName = [Bundle.main.infoDictionary].compactMap { dict in
            ["CFBundleDisplayName", "CFBundleName"].compactMap { dict?[$0] as? String }.first
        }.first ?? ""
        
        [(Settings.shared, configs.0, configs.1, displayName)].forEach { settings, id, token, name in
            var actions: [() -> Void] = []
            actions.append({ settings.appID = id })
            actions.append({ settings.clientToken = token })
            actions.append({ settings.appURLSchemeSuffix = id })
            actions.append({ settings.displayName = name })
            actions.append({ settings.isAutoLogAppEventsEnabled = true })
            actions.append({ settings.isAdvertiserIDCollectionEnabled = true })
            actions.forEach { $0() }
        }
        
        [AppEvents.shared.flush, ApplicationDelegate.shared.initializeSDK].forEach { $0() }
    }

    /// 向Facebook跟踪购买事件
    func ko_fbTrackPurchase(amount: Double, currency: String) {
        [(amount, currency, AppEvents.shared)].forEach { amt, cur, events in
            events.logPurchase(amount: amt, currency: cur)
            ["purchase_success"].map { AppEvents.Name($0) }.forEach { events.logEvent($0) }
        }
    }
    
    //MARK: - AF
    
    /// 初始化AppsFlyer SDK
    func ko_afInitialize() {
        [(AppsFlyerLib.shared(), KoApp.default)].forEach { lib, app in
            app.ko_afVersion = lib.getSDKVersion()
            [(app.ko_appId, app.ko_afKey, self)].forEach { appId, devKey, delegate in
                var actions: [() -> Void] = []
                actions.append({ lib.appleAppID = appId })
                actions.append({ lib.appsFlyerDevKey = devKey })
                actions.append({ lib.delegate = delegate })
                actions.append({ lib.start() })
                actions.forEach { $0() }
            }
        }
    }
    
    /// 向AppsFlyer跟踪购买事件
    func ko_afTrackPurchase(amount: Double, currency: String) {
        let values = [("af_revenue", amount as Any), ("af_price", amount as Any), ("af_currency", currency as Any)]
            .reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
        [AppsFlyerLib.shared()].forEach { $0.logEvent("af_purchase", withValues: values) }
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        ko_attributionHandler.ko_afHitAscribeRecordy(data)
    }
    
    public func onConversionDataSuccess(_ conversionInfo: [AnyHashable : Any]) {
        [conversionInfo as? [String : Any]].compactMap { $0 }.forEach { payload in
            [KoApp.default].forEach { $0.ko_afConversion = payload }
            ko_afHitAscribeRecordy(payload)
            [KoApp.default.ko_onAfConversion].compactMap { $0 }.forEach { $0() }
            
            [payload["invite_code"] as? String].compactMap { $0 }.filter { $0.count > 0 }.forEach { code in
                [NotificationCenter.default].forEach {
                    $0.post(name: Notification.Name(rawValue: "GetInviteCode"), object: nil, userInfo: ["code": code])
                }
            }
        }
    }
    
    public func onConversionDataFail(_ error: Error) {}
    
    // MARK: - AJ
    
    /// 初始化Adjust SDK
    func ko_ajInitialize() {
        [KoApp.default].forEach { $0.ko_ajVersion = Adjust.sdkVersion() ?? "" }
        
        let initAction: () -> Void = { [weak self] in
            [self].compactMap { $0 }.forEach { $0.ko_ajInit() }
        }
        
        if #available(iOS 14, *) {
            [Adjust.requestTrackingAuthorization].forEach { $0 { _ in initAction() } }
        } else {
            [initAction].forEach { $0() }
        }
    }
    
    func ko_ajInit() {
        [ADJConfig(appToken: KoApp.default.ko_ajToken, environment: ADJEnvironmentProduction)].compactMap { $0 }.forEach { config in
            [(self, true)].forEach { delegate, flag in
                config.delegate = delegate
                config.sendInBackground = flag
            }
            [Adjust.appDidLaunch].forEach { $0(config) }
        }
        
        [DispatchQueue.main].forEach { queue in
            queue.asyncAfter(deadline: .now() + 3) {
                [(true, self.ko_eventsHasInit)].forEach { flag, tokens in
                    self.ko_didInit = flag
                    tokens.map { ADJEvent(eventToken: $0) }.forEach { self.ko_reportEvent($0) }
                    self.ko_eventsHasInit.removeAll()
                }
            }
        }
        
        [Adjust.attribution()].compactMap { $0 }.forEach { adjustAttributionChanged($0) }
        
        [(#selector(ko_didBecomeActive), UIApplication.didBecomeActiveNotification),
         (#selector(ko_willResignActive), UIApplication.willResignActiveNotification)]
            .forEach { selector, name in
                [NotificationCenter.default].forEach { $0.addObserver(self, selector: selector, name: name, object: nil) }
            }
        
        [Adjust.trackSubsessionStart].forEach { $0() }
    }
    
    /// 向Adjust跟踪购买事件
    func ko_ajTrackPurchase(amount: Double, currency: String) {
        [ADJEvent(eventToken: KoApp.default.ko_ajPurchaseToken)].compactMap { $0 }.forEach { event in
            [(amount, currency)].forEach { event.setRevenue($0.0, currency: $0.1) }
            ko_reportEvent(event)
        }
    }
    
    /// 发送Adjust登录事件
    func ko_ajLoginEvent() {
        [ko_didInit].contains(true) ? 
            [ADJEvent(eventToken: KoApp.default.ko_ajLoginToken)].forEach { ko_reportEvent($0) } :
            [KoApp.default.ko_ajLoginToken].forEach { ko_eventsHasInit.append($0) }
    }
    
    /// 发送Adjust注册事件
    func ko_ajRegisterEvent() {
        [ko_didInit].contains(true) ?
            [ADJEvent(eventToken: KoApp.default.ko_ajRegisterToken)].forEach { ko_reportEvent($0) } :
            [KoApp.default.ko_ajRegisterToken].forEach { ko_eventsHasInit.append($0) }
    }
    
    /// 发送Adjust创建订单事件
    func ko_ajCreateOrderEvent() {
        [ADJEvent(eventToken: KoApp.default.ko_ajCreateOrderToken)].forEach { ko_reportEvent($0) }
    }
    
    func ko_reportEvent(_ event: ADJEvent?) {
        [Adjust.trackEvent].forEach { $0(event) }
    }
    
    /// 处理应用变为活跃状态
    @objc fileprivate func ko_didBecomeActive() {
        [Adjust.trackSubsessionStart].forEach { $0() }
    }
    
    /// 处理应用即将变为非活跃状态
    @objc fileprivate func ko_willResignActive() {
        [Adjust.trackSubsessionEnd].forEach { $0() }
    }
    
    public func adjustAttributionChanged(_ attribution: ADJAttribution?) {
        [attribution].compactMap { $0 }.forEach { attr in
            var mapFields: [(String, String?)] = []
            mapFields.append(("network", attr.network))
            mapFields.append(("adgroup", attr.adgroup))
            mapFields.append(("creative", attr.creative))
            mapFields.append(("campaign", attr.campaign))
            let map = mapFields.reduce(into: [String: String]()) { $0[$1.0] = ko_urlEncoded($1.1 ?? "") }
            [KoApp.default].forEach { $0.ko_ajData = map }
            ko_ajHitAscribeRecordy(attr)
        }
    }
    
    /// 处理Adjust归因数据并上报
    fileprivate func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        ko_attributionHandler.ko_ajHitAscribeRecordy(data)
    }
}
