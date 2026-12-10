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
    private var ko_configurationContext: [String: Any] = [:]
    
    /* 原实现保留：
    public func ko_registerPush() {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { granted, error in
            DispatchQueue.main.async {
                UIApplication.shared.applicationIconBadgeNumber = 0
                if granted {
                    UIApplication.shared.registerForRemoteNotifications()
                }
                self.ko_updateRemotePushStatus(granted)
                NotificationCenter.default.addObserver(self, selector: #selector(self.ko_onEnterForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
            }
        }
        UNUserNotificationCenter.current().delegate = self
    }
    */
    public func ko_registerPush() {
        let center = UNUserNotificationCenter.current()
        ko_requestNotificationPermission(center)
        ko_assignNotificationDelegate(center)
    }
    
    /// 指定通知中心代理
    private func ko_assignNotificationDelegate(_ center: UNUserNotificationCenter) {
        center.delegate = self
    }
    
    /// 请求通知权限
    private func ko_requestNotificationPermission(_ center: UNUserNotificationCenter) {
        let authOptions: UNAuthorizationOptions = [.alert, .sound]
        center.requestAuthorization(options: authOptions) { granted, _ in
            self.ko_processAuthorizationResponse(granted)
        }
    }
    
    /// 处理授权响应
    private func ko_processAuthorizationResponse(_ granted: Bool) {
        DispatchQueue.main.async {
            self.ko_handleAuthorizationResult(granted)
        }
    }
    
    /// 处理授权结果
    private func ko_handleAuthorizationResult(_ isGranted: Bool) {
        ko_clearApplicationBadge()
        
        if isGranted {
            ko_activateRemoteNotifications()
        }
        
        ko_updateRemotePushStatus(isGranted)
        ko_setupForegroundObserver()
    }
    
    /// 清除应用角标
    private func ko_clearApplicationBadge() {
        UIApplication.shared.applicationIconBadgeNumber = 0
    }
    
    /// 激活远程通知
    private func ko_activateRemoteNotifications() {
        UIApplication.shared.registerForRemoteNotifications()
    }
    
    /// 设置前台观察者
    private func ko_setupForegroundObserver() {
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_onEnterForeground),
            name: UIApplication.willEnterForegroundNotification,
            object: nil
        )
    }
    
    /* 原实现保留：
    public func ko_onWebJsReady() {
        ko_webJsIsReady = true
        let allJs = Array(ko_pendingJs)
        ko_pendingJs.removeAll()
        for js in allJs {
            ko_evaluateJs?(js)
        }
        let localPushs = Array(ko_pendingLocalPush)
        ko_pendingLocalPush.removeAll()
        for userInfo in localPushs {
            ko_onLocalPush?(userInfo)
        }
    }
    */
    public func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_processPendingJavaScripts()
        ko_processPendingLocalNotifications()
    }
    
    /// 处理待执行的JavaScript
    private func ko_processPendingJavaScripts() {
        let scripts = ko_extractAndClearPendingScripts()
        ko_executeScriptBatch(scripts)
    }
    
    /// 提取并清空待执行脚本
    private func ko_extractAndClearPendingScripts() -> [String] {
        let captured = Array(ko_pendingJs)
        ko_pendingJs.removeAll()
        return captured
    }
    
    /// 批量执行脚本
    private func ko_executeScriptBatch(_ scripts: [String]) {
        scripts.forEach { script in
            ko_evaluateJs?(script)
        }
    }
    
    /// 处理待处理的本地通知
    private func ko_processPendingLocalNotifications() {
        let notifications = ko_extractAndClearPendingNotifications()
        ko_dispatchLocalNotifications(notifications)
    }
    
    /// 提取并清空待处理通知
    private func ko_extractAndClearPendingNotifications() -> [[String: Any]] {
        let captured = Array(ko_pendingLocalPush)
        ko_pendingLocalPush.removeAll()
        return captured
    }
    
    /// 分发本地通知
    private func ko_dispatchLocalNotifications(_ notifications: [[String: Any]]) {
        notifications.forEach { info in
            ko_onLocalPush?(info)
        }
    }
    
    /* 原实现保留：
    @objc func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { settings in
            let isGranted =
            settings.authorizationStatus == .authorized ||
            settings.authorizationStatus == .provisional
            
            DispatchQueue.main.async {
                self.ko_updateRemotePushStatus(isGranted)
            }
        }
    }
    */
    @objc func ko_onEnterForeground() {
        ko_fetchCurrentNotificationSettings { settings in
            let authorized = self.ko_evaluateAuthorizationStatus(settings)
            self.ko_syncPushStatusOnMainThread(authorized)
        }
    }
    
    /// 获取当前通知设置
    private func ko_fetchCurrentNotificationSettings(_ handler: @escaping (UNNotificationSettings) -> Void) {
        UNUserNotificationCenter.current().getNotificationSettings(completionHandler: handler)
    }
    
    /// 评估授权状态
    private func ko_evaluateAuthorizationStatus(_ settings: UNNotificationSettings) -> Bool {
        let status = settings.authorizationStatus
        let isAuthorized = status == .authorized
        let isProvisional = status == .provisional
        return isAuthorized || isProvisional
    }
    
    /// 在主线程同步推送状态
    private func ko_syncPushStatusOnMainThread(_ isAuthorized: Bool) {
        DispatchQueue.main.async {
            self.ko_updateRemotePushStatus(isAuthorized)
        }
    }
    
    /* 原实现保留：
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        var jsStr = "updatePushStatus('"
        jsStr += (enable ? "1" : "0")
        jsStr += "');"
        ko_evaluateJavaScrpit(jsStr)
    }
    */
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        let statusScript = ko_buildPushStatusScript(enable)
        ko_evaluateJavaScrpit(statusScript)
    }
    
    /// 构建推送状态脚本
    private func ko_buildPushStatusScript(_ isEnabled: Bool) -> String {
        let statusValue = ko_convertBoolToStatusString(isEnabled)
        return ko_assemblePushStatusFunction(statusValue)
    }
    
    /// 转换布尔值为状态字符串
    private func ko_convertBoolToStatusString(_ value: Bool) -> String {
        return value ? "1" : "0"
    }
    
    /// 组装推送状态函数
    private func ko_assemblePushStatusFunction(_ status: String) -> String {
        var script = "updatePushStatus('"
        script = script + status
        script = script + "');"
        return script
    }
    
    /* 原实现保留：
    private func ko_evaluateJavaScrpit(_ text: String) {
        if ko_webJsIsReady {
            ko_evaluateJs?(text)
        } else {
            ko_pendingJs.append(text)
        }
    }
    */
    private func ko_evaluateJavaScrpit(_ text: String) {
        let shouldExecuteImmediately = ko_checkWebReadiness()
        
        if shouldExecuteImmediately {
            ko_executeJavaScriptDirectly(text)
        } else {
            ko_queueJavaScriptForLater(text)
        }
    }
    
    /// 检查Web就绪状态
    private func ko_checkWebReadiness() -> Bool {
        return ko_webJsIsReady
    }
    
    /// 直接执行JavaScript
    private func ko_executeJavaScriptDirectly(_ script: String) {
        ko_evaluateJs?(script)
    }
    
    /// 将JavaScript加入队列待执行
    private func ko_queueJavaScriptForLater(_ script: String) {
        ko_pendingJs.append(script)
    }

    /* 原实现保留：
    public func ko_connect() {
        if ko_pushConfigFinish || ko_isConnecting {
            return
        }
        
        let configItems = ko_getConfigItem()
        var appKey = ""
        if let key = configItems["rc_app_key"] as? String, key.count > 0, key != "null" {
            appKey = key
            ko_isNewKey = true
        } else {
            ko_isNewKey = false
            appKey = (configItems["rck"] as? String) ?? ""
        }
        if appKey.count == 0 || appKey == "null" {
            ko_finish(nil)
            return
        }
        ko_isConnecting = true
        ko_timer = Timer(timeInterval: 8, repeats: false, block: { [weak self] timer in
            guard let self = self else {
                return
            }
            if timer == self.ko_timer {
                self.ko_timer = nil
            }
            self.ko_finish(nil)
        })
        RunLoop.main.add(ko_timer!, forMode: .common)
        let areaCodeString = ((configItems["rc_area_code"] as? String) ?? "SG").uppercased()
        let option = RCInitOption()
        if areaCodeString == "BJ" {
            option.areaCode = .BJ
        } else if areaCodeString == "NA" {
            option.areaCode = .NA
        } else if areaCodeString == "SG_B" {
            option.areaCode = .SG_B
        } else if areaCodeString == "SA" {
            option.areaCode = .SA
        } else if areaCodeString == "OMAN" {
            option.areaCode = .oman
        } else {
            option.areaCode = .SG
        }
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
        
        ko_startConnect(ko_isNewKey ? appKey : nil)
    }
    */
    public func ko_connect() {
        guard ko_validateConnectionPrerequisites() else { return }
        
        ko_configurationContext = ko_getConfigItem()
        
        guard let appKey = ko_extractAndValidateAppKey() else {
            ko_finish(nil)
            return
        }
        
        ko_beginConnectionProcess()
        ko_scheduleConnectionTimeout()
        
        let sdkOption = ko_createSDKOptionFromConfig()
        ko_initializeRongCloudSDK(appKey, sdkOption)
        
        let keyParameter = ko_isNewKey ? appKey : nil
        ko_startConnect(keyParameter)
    }
    
    /// 验证连接前提条件
    private func ko_validateConnectionPrerequisites() -> Bool {
        let alreadyFinished = ko_pushConfigFinish
        let currentlyConnecting = ko_isConnecting
        return !alreadyFinished && !currentlyConnecting
    }
    
    /// 提取并验证AppKey
    private func ko_extractAndValidateAppKey() -> String? {
        let primaryKey = ko_configurationContext["rc_app_key"] as? String
        
        if let key = primaryKey, ko_isValidKey(key) {
            ko_isNewKey = true
            return key
        }
        
        ko_isNewKey = false
        let fallbackKey = ko_configurationContext["rck"] as? String
        
        guard let key = fallbackKey, ko_isValidKey(key) else {
            return nil
        }
        
        return key
    }
    
    /// 验证key是否有效
    private func ko_isValidKey(_ key: String) -> Bool {
        return key.count > 0 && key != "null"
    }
    
    /// 开始连接过程
    private func ko_beginConnectionProcess() {
        ko_isConnecting = true
    }
    
    /// 调度连接超时
    private func ko_scheduleConnectionTimeout() {
        let timeout: TimeInterval = 8.0
        ko_timer = Timer(timeInterval: timeout, repeats: false) { [weak self] timer in
            guard let self = self else { return }
            self.ko_handleConnectionTimeout(timer)
        }
        RunLoop.main.add(ko_timer!, forMode: .common)
    }
    
    /// 处理连接超时
    private func ko_handleConnectionTimeout(_ timer: Timer) {
        if timer == ko_timer {
            ko_timer = nil
        }
        ko_finish(nil)
    }
    
    /// 从配置创建SDK选项
    private func ko_createSDKOptionFromConfig() -> RCInitOption {
        let areaString = ko_configurationContext["rc_area_code"] as? String
        let normalizedArea = (areaString ?? "SG").uppercased()
        
        let option = RCInitOption()
        option.areaCode = ko_mapAreaStringToCode(normalizedArea)
        return option
    }
    
    /// 映射区域字符串到代码
    private func ko_mapAreaStringToCode(_ area: String) -> RCAreaCode {
        if area == "BJ" {
            return .BJ
        } else if area == "NA" {
            return .NA
        } else if area == "SG_B" {
            return .SG_B
        } else if area == "SA" {
            return .SA
        } else if area == "OMAN" {
            return .oman
        } else {
            return .SG
        }
    }
    
    /// 初始化融云SDK
    private func ko_initializeRongCloudSDK(_ appKey: String, _ option: RCInitOption) {
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
    }
    
    /* 原实现保留：
    public func ko_finish(_ status: String?) {
        if ko_pushConfigFinish {
            return
        }
        if let timer = ko_timer {
            timer.invalidate()
            ko_timer = nil
        }
        RCCoreClient.shared().disconnect()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            var jsStr = "pushConfigFinish('"
            jsStr += (status ?? "")
            jsStr += "');"
            self.ko_evaluateJavaScrpit(jsStr)
        }
    }
    */
    public func ko_finish(_ status: String?) {
        guard !ko_pushConfigFinish else { return }
        
        ko_cancelScheduledTimer()
        ko_terminateRongCloudConnection()
        
        let delayInterval: TimeInterval = 0.5
        ko_scheduleFinalizationTasks(status, delayInterval)
    }
    
    /// 取消已调度的定时器
    private func ko_cancelScheduledTimer() {
        guard let activeTimer = ko_timer else { return }
        activeTimer.invalidate()
        ko_timer = nil
    }
    
    /// 终止融云连接
    private func ko_terminateRongCloudConnection() {
        RCCoreClient.shared().disconnect()
    }
    
    /// 调度完成任务
    private func ko_scheduleFinalizationTasks(_ status: String?, _ delay: TimeInterval) {
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
            self.ko_executeFinalizationPhase(status)
        }
    }
    
    /// 执行完成阶段
    private func ko_executeFinalizationPhase(_ status: String?) {
        ko_resetConnectionState()
        ko_markConfigurationComplete()
        
        let finishScript = ko_constructFinishScript(status)
        ko_evaluateJavaScrpit(finishScript)
    }
    
    /// 重置连接状态
    private func ko_resetConnectionState() {
        ko_isConnecting = false
    }
    
    /// 标记配置完成
    private func ko_markConfigurationComplete() {
        ko_pushConfigFinish = true
    }
    
    /// 构造完成脚本
    private func ko_constructFinishScript(_ status: String?) -> String {
        let statusText = status ?? ""
        var script = "pushConfigFinish('"
        script = script + statusText
        script = script + "');"
        return script
    }
    
    /* 原实现保留：
    private func ko_startConnect(_ string: String?) {
        var parameters: [String: String] = [:]
        if let appKey = string {
            parameters["appKey"] = appKey
        }
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self else {
                return
            }
            guard !self.ko_pushConfigFinish, res.ko_code == 0, let token = res.ko_data as? String, token.count > 0 else {
                self.ko_finish(nil)
                return
            }
            RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
                guard let self = self else {
                    return
                }
                self.ko_finish(token)
            })
        }
    }
    */
    private func ko_startConnect(_ string: String?) {
        let requestParams = ko_prepareTokenRequestParameters(string)
        let networkClient = KoDependencyContainer.default.ko_networkClient
        let tokenEndpoint = KoApp.default.ko_getRCToken
        
        networkClient.ko_post(url: tokenEndpoint, parameters: requestParams) { [weak self] response in
            self?.ko_processTokenResponse(response)
        }
    }
    
    /// 准备Token请求参数
    private func ko_prepareTokenRequestParameters(_ appKey: String?) -> [String: String] {
        var params: [String: String] = [:]
        
        if let key = appKey {
            params["appKey"] = key
        }
        
        return params
    }
    
    /// 处理Token响应
    private func ko_processTokenResponse(_ response: KoNetworkResponse) {
        let isCodeValid = response.ko_code == 0
        let hasValidToken = ko_extractValidToken(response)
        
        guard !ko_pushConfigFinish, isCodeValid, let tokenData = hasValidToken, tokenData.count > 0 else {
            ko_finish(nil)
            return
        }
        
        ko_establishRongCloudConnection(tokenData)
    }
    
    /// 提取有效Token
    private func ko_extractValidToken(_ response: KoNetworkResponse) -> String? {
        return response.ko_data as? String
    }
    
    /// 建立融云连接
    private func ko_establishRongCloudConnection(_ token: String) {
        RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
            guard let self = self else { return }
            self.ko_finish(token)
        })
    }
    
    /* 原实现保留：
    private func ko_getConfigItem() -> [String: Any] {
        var configItems: [String: Any] = [:]
        if let items = KoApp.default.ko_config?["items"] as? [[String: Any]] {
            var itemMap = [String: Any]()
            var key: String?
            var value: Any?
            for item in items {
                key = item["name"] as? String
                value = item["data"]
                if key != nil && value != nil {
                    itemMap[key!] = value
                }
            }
            configItems = itemMap
        }
        return configItems
    }
    */
    private func ko_getConfigItem() -> [String: Any] {
        guard let rawItems = ko_extractRawConfigItems() else {
            return [:]
        }
        
        return ko_transformItemsToMap(rawItems)
    }
    
    /// 提取原始配置项
    private func ko_extractRawConfigItems() -> [[String: Any]]? {
        guard let config = KoApp.default.ko_config else { return nil }
        return config["items"] as? [[String: Any]]
    }
    
    /// 转换项目列表为映射
    private func ko_transformItemsToMap(_ items: [[String: Any]]) -> [String: Any] {
        var resultMap: [String: Any] = [:]
        
        items.forEach { item in
            if let pair = ko_extractKeyValuePair(item) {
                resultMap[pair.key] = pair.value
            }
        }
        
        return resultMap
    }
    
    /// 提取键值对
    private func ko_extractKeyValuePair(_ item: [String: Any]) -> (key: String, value: Any)? {
        guard let key = item["name"] as? String,
              let value = item["data"] else {
            return nil
        }
        return (key, value)
    }
    
    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse, withCompletionHandler completionHandler: @escaping () -> Void) {
        
        let userInfo = response.notification.request.content.userInfo
        
        var isLocalPush = false

        if let payloadStr = userInfo["payload"] as? String,
           let data = payloadStr.data(using: .utf8),
           let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let sfIsLocal = payload["sfIsLocal"] as? String {

            isLocalPush = sfIsLocal == "1"
        }
        
        if isLocalPush {
            if let userInfo = userInfo as? [String: Any] {
                if ko_webJsIsReady {
                    ko_onLocalPush?(userInfo)
                } else {
                    ko_pendingLocalPush.append(userInfo)
                }
            }
        } else {
            if JSONSerialization.isValidJSONObject(userInfo),
               let data = try? JSONSerialization.data(withJSONObject: userInfo, options: []),
               let json = String(data: data, encoding: .utf8) {
                
                let escapedJson = json
                    .replacingOccurrences(of: "\\", with: "\\\\")
                    .replacingOccurrences(of: "\"", with: "\\\"")
                    .replacingOccurrences(of: "\n", with: "\\n")
                    .replacingOccurrences(of: "\r", with: "")
                
                let jsStr = "clickPush(" +
                "\"" +
                escapedJson +
                "\"" +
                ");"
                self.ko_evaluateJavaScrpit(jsStr)
            }
        }
        
        completionHandler()
    }
}
