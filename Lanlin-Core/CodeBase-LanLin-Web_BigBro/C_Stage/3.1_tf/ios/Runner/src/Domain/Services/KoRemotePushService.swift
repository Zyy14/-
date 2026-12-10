//
//  KoRemotePushService.swift
//  Runner
//
//  Created by apple on 2026/1/26.
//

import Foundation
import RongIMLibCore
import UserNotifications

class KoRemotePushService: NSObject, UNUserNotificationCenterDelegate {
    static let ko_shared = KoRemotePushService()
    
    public var ko_pushConfigFinish = false
    public var ko_evaluateJs: ((String) -> Void)?
    public var ko_onLocalPush: (([String: Any]) -> Void)?
    public var ko_remotePushEnable = false
    
    private var ko_timer: Timer?
    private var ko_isNewKey = false
    private var ko_isConnecting = false
    private var ko_pendingJs: [String] = []
    private var ko_webJsIsReady = false
    private var ko_pendingLocalPush: [[String: Any]] = []
    
    private lazy var ko_areaCodeResolver: KoAreaCodeResolver = {
        return KoAreaCodeResolver()
    }()
    
    public func ko_registerPush() {
        let notificationCenter = UNUserNotificationCenter.current()
        notificationCenter.delegate = self
        ko_requestPushAuthorization(notificationCenter)
    }
    
    /// 请求推送授权
    private func ko_requestPushAuthorization(_ center: UNUserNotificationCenter) {
        let authOptions: UNAuthorizationOptions = [.alert, .sound]
        center.requestAuthorization(options: authOptions) { [weak self] granted, _ in
            DispatchQueue.main.async {
                self?.ko_handleAuthorizationResult(granted)
            }
        }
    }
    
    /// 处理授权结果
    private func ko_handleAuthorizationResult(_ granted: Bool) {
        UIApplication.shared.applicationIconBadgeNumber = 0
        if granted {
            UIApplication.shared.registerForRemoteNotifications()
        }
        ko_updateRemotePushStatus(granted)
        let foregroundNotification = UIApplication.willEnterForegroundNotification
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onEnterForeground), name: foregroundNotification, object: nil)
    }
    
    public func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_flushPendingJsQueue()
        ko_flushPendingLocalPushQueue()
    }
    
    /// 刷新待处理的JS队列
    private func ko_flushPendingJsQueue() {
        let pendingItems = Array(ko_pendingJs)
        ko_pendingJs.removeAll()
        pendingItems.forEach { jsCode in
            ko_evaluateJs?(jsCode)
        }
    }
    
    /// 刷新待处理的本地推送队列
    private func ko_flushPendingLocalPushQueue() {
        let pendingPushes = Array(ko_pendingLocalPush)
        ko_pendingLocalPush.removeAll()
        pendingPushes.forEach { info in
            ko_onLocalPush?(info)
        }
    }
    
    @objc func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            let authStatus = settings.authorizationStatus
            let isGranted = authStatus == .authorized || authStatus == .provisional
            DispatchQueue.main.async {
                self?.ko_updateRemotePushStatus(isGranted)
            }
        }
    }
    
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        let statusValue = enable ? "1" : "0"
        let jsStr = "updatePushStatus('" + statusValue + "');"
        ko_evaluateJavaScrpit(jsStr)
    }
    
    private func ko_evaluateJavaScrpit(_ text: String) {
        switch ko_webJsIsReady {
        case true:
            ko_evaluateJs?(text)
        case false:
            ko_pendingJs.append(text)
        }
    }

    public func ko_connect() {
        guard ko_canInitiateConnection() else { return }
        let connectionConfig = ko_resolveConnectionConfig()
        guard let appKey = connectionConfig["appKey"] as? String, appKey.isEmpty == false else {
            ko_finish(nil)
            return
        }
        ko_initiateConnection(connectionConfig)
    }
    
    /// 检查是否可以发起连接
    private func ko_canInitiateConnection() -> Bool {
        let isFinished = ko_pushConfigFinish
        let isConnecting = ko_isConnecting
        return isFinished == false && isConnecting == false
    }
    
    /// 解析连接配置
    private func ko_resolveConnectionConfig() -> [String: Any] {
        var config: [String: Any] = [:]
        let configItems = ko_getConfigItem()
        let newKeyValue = configItems["rc_app_key"] as? String
        let legacyKeyValue = configItems["rck"] as? String
        let isNewKeyValid = newKeyValue != nil && newKeyValue?.count ?? 0 > 0 && newKeyValue != "null"
        if isNewKeyValid {
            config["appKey"] = newKeyValue
            config["isNewKey"] = true
            ko_isNewKey = true
        } else {
            config["appKey"] = legacyKeyValue ?? ""
            config["isNewKey"] = false
            ko_isNewKey = false
        }
        config["areaCode"] = configItems["rc_area_code"] as? String ?? "SG"
        return config
    }
    
    /// 发起连接
    private func ko_initiateConnection(_ config: [String: Any]) {
        let appKey = config["appKey"] as? String ?? ""
        let isNewKey = config["isNewKey"] as? Bool ?? false
        let areaCodeStr = config["areaCode"] as? String ?? "SG"
        guard appKey.count > 0 && appKey != "null" else {
            ko_finish(nil)
            return
        }
        ko_isConnecting = true
        ko_setupConnectionTimeout()
        let option = ko_areaCodeResolver.ko_createInitOption(areaCodeStr)
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
        let connectParam = isNewKey ? appKey : nil
        ko_startConnect(connectParam)
    }
    
    /// 设置连接超时
    private func ko_setupConnectionTimeout() {
        let timeout = Timer(timeInterval: 8, repeats: false) { [weak self] timer in
            guard let self = self else { return }
            if timer == self.ko_timer {
                self.ko_timer = nil
            }
            self.ko_finish(nil)
        }
        ko_timer = timeout
        RunLoop.main.add(timeout, forMode: .common)
    }
    
    public func ko_finish(_ status: String?) {
        guard ko_pushConfigFinish == false else { return }
        ko_cleanupTimer()
        RCCoreClient.shared().disconnect()
        ko_scheduleFinishCompletion(status)
    }
    
    /// 清理定时器
    private func ko_cleanupTimer() {
        guard let timer = ko_timer else { return }
        timer.invalidate()
        ko_timer = nil
    }
    
    /// 调度完成回调
    private func ko_scheduleFinishCompletion(_ status: String?) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            guard let self = self else { return }
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            let statusStr = status ?? ""
            let jsStr = "pushConfigFinish('" + statusStr + "');"
            self.ko_evaluateJavaScrpit(jsStr)
        }
    }
    
    private func ko_startConnect(_ string: String?) {
        var parameters: [String: String] = [:]
        if let appKey = string {
            parameters["appKey"] = appKey
        }
        let networkClient = KoDependencyContainer.default.ko_networkClient
        networkClient.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            self?.ko_handleTokenResponse(res)
        }
    }
    
    /// 处理Token响应
    private func ko_handleTokenResponse(_ response: KoNetworkResponse) {
        guard ko_pushConfigFinish == false else {
            ko_finish(nil)
            return
        }
        guard response.ko_code == 0 else {
            ko_finish(nil)
            return
        }
        guard let token = response.ko_data as? String, token.count > 0 else {
            ko_finish(nil)
            return
        }
        ko_connectWithToken(token)
    }
    
    /// 使用Token连接
    private func ko_connectWithToken(_ token: String) {
        RCCoreClient.shared().connect(withToken: token, dbOpened: nil) { [weak self] _ in
            self?.ko_finish(token)
        }
    }
    
    private func ko_getConfigItem() -> [String: Any] {
        guard let config = KoApp.default.ko_config else { return [:] }
        guard let items = config["items"] as? [[String: Any]] else { return [:] }
        var itemMap: [String: Any] = [:]
        items.forEach { item in
            guard let key = item["name"] as? String else { return }
            guard let value = item["data"] else { return }
            itemMap[key] = value
        }
        return itemMap
    }
    
    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse, withCompletionHandler completionHandler: @escaping () -> Void) {
        let userInfo = response.notification.request.content.userInfo
        let isLocal = ko_checkIsLocalPush(userInfo)
        ko_dispatchPushNotification(userInfo, isLocal: isLocal)
        completionHandler()
    }
    
    /// 检查是否是本地推送
    private func ko_checkIsLocalPush(_ userInfo: [AnyHashable: Any]) -> Bool {
        guard let payloadStr = userInfo["payload"] as? String else { return false }
        guard let data = payloadStr.data(using: .utf8) else { return false }
        guard let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return false }
        guard let sfIsLocal = payload["sfIsLocal"] as? String else { return false }
        return sfIsLocal == "1"
    }
    
    /// 分发推送通知
    private func ko_dispatchPushNotification(_ userInfo: [AnyHashable: Any], isLocal: Bool) {
        switch isLocal {
        case true:
            ko_handleLocalPush(userInfo)
        case false:
            ko_handleRemotePush(userInfo)
        }
    }
    
    /// 处理本地推送
    private func ko_handleLocalPush(_ userInfo: [AnyHashable: Any]) {
        guard let info = userInfo as? [String: Any] else { return }
        switch ko_webJsIsReady {
        case true:
            ko_onLocalPush?(info)
        case false:
            ko_pendingLocalPush.append(info)
        }
    }
    
    /// 处理远程推送
    private func ko_handleRemotePush(_ userInfo: [AnyHashable: Any]) {
        guard JSONSerialization.isValidJSONObject(userInfo) else { return }
        guard let data = try? JSONSerialization.data(withJSONObject: userInfo, options: []) else { return }
        guard let json = String(data: data, encoding: .utf8) else { return }
        let escapedJson = ko_escapeJsonString(json)
        let jsStr = "clickPush(" + "\"" + escapedJson + "\"" + ");"
        ko_evaluateJavaScrpit(jsStr)
    }
    
    /// 转义JSON字符串
    private func ko_escapeJsonString(_ json: String) -> String {
        var result = json
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "\"", with: "\\\"")
        result = result.replacingOccurrences(of: "\n", with: "\\n")
        result = result.replacingOccurrences(of: "\r", with: "")
        return result
    }
}

/// 区域码解析器
class KoAreaCodeResolver {
    
    /// 创建初始化选项
    func ko_createInitOption(_ areaCodeStr: String) -> RCInitOption {
        let option = RCInitOption()
        let normalizedCode = areaCodeStr.uppercased()
        option.areaCode = ko_mapAreaCode(normalizedCode)
        return option
    }
    
    /// 映射区域码
    private func ko_mapAreaCode(_ code: String) -> RCAreaCode {
        var areaCodeMap: [String: RCAreaCode] = [:]
        areaCodeMap["BJ"] = .BJ
        areaCodeMap["NA"] = .NA
        areaCodeMap["SG_B"] = .SG_B
        areaCodeMap["SA"] = .SA
        areaCodeMap["OMAN"] = .oman
        areaCodeMap["SG"] = .SG
        return areaCodeMap[code] ?? .SG
    }
}
