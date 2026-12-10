//
//  KoRemotePushService.swift
//  Runner
//
//  Created by apple on 2026/1/26.
//

import Foundation
import RongIMLibCore
import UserNotifications

/// 融云区域码映射器
private class KoAreaCodeMapper: NSObject {
    private var ko_mappingTable: [String: () -> RCAreaCode] = [:]
    
    override init() {
        super.init()
        ko_mappingTable["BJ"] = { .BJ }
        ko_mappingTable["NA"] = { .NA }
        ko_mappingTable["SG_B"] = { .SG_B }
        ko_mappingTable["SA"] = { .SA }
        ko_mappingTable["OMAN"] = { .oman }
    }
    
    /// 通过字符串查找区域码
    func ko_resolve(_ code: String) -> RCAreaCode {
        let upperCode = code.uppercased()
        if let factory = ko_mappingTable[upperCode] {
            return factory()
        }
        return .SG
    }
}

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
    private lazy var ko_areaMapper: KoAreaCodeMapper = {
        return KoAreaCodeMapper()
    }()
    
    public func ko_registerPush() {
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { [weak self] granted, _ in
            guard let self = self else { return }
            DispatchQueue.main.async {
                self.ko_applyPushAuthorization(granted)
            }
        }
        center.delegate = self
    }
    
    public func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_drainPendingJs()
        ko_drainPendingLocalPush()
    }
    
    @objc func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            guard let self = self else { return }
            let granted = self.ko_evaluateAuthorizationStatus(settings)
            DispatchQueue.main.async {
                self.ko_updateRemotePushStatus(granted)
            }
        }
    }
    
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        var jsStr = "updatePushStatus('"
        jsStr += (enable ? "1" : "0")
        jsStr += "');"
        ko_evaluateJavaScrpit(jsStr)
    }
    
    private func ko_evaluateJavaScrpit(_ text: String) {
        if ko_webJsIsReady {
            ko_evaluateJs?(text)
        } else {
            ko_pendingJs.append(text)
        }
    }

    public func ko_connect() {
        guard !ko_pushConfigFinish, !ko_isConnecting else { return }
        
        let configItems = ko_getConfigItem()
        let keyResolution = ko_resolveAppKey(configItems)
        guard let appKey = keyResolution["key"] as? String, !appKey.isEmpty, appKey != "null" else {
            ko_finish(nil)
            return
        }
        ko_isNewKey = (keyResolution["isNew"] as? Bool) ?? false
        
        ko_isConnecting = true
        ko_installTimeoutTimer()
        
        let areaCodeString = (configItems["rc_area_code"] as? String) ?? "SG"
        let option = RCInitOption()
        option.areaCode = ko_areaMapper.ko_resolve(areaCodeString)
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
        
        ko_startConnect(ko_isNewKey ? appKey : nil)
    }
    
    public func ko_finish(_ status: String?) {
        guard !ko_pushConfigFinish else { return }
        ko_invalidateTimer()
        RCCoreClient.shared().disconnect()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            guard let self = self else { return }
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            var jsStr = "pushConfigFinish('"
            jsStr += (status ?? "")
            jsStr += "');"
            self.ko_evaluateJavaScrpit(jsStr)
        }
    }
    
    private func ko_startConnect(_ string: String?) {
        var parameters: [String: String] = [:]
        string.flatMap { parameters["appKey"] = $0 }
        
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self else { return }
            let tokenResult = self.ko_extractToken(res)
            guard let token = tokenResult else {
                self.ko_finish(nil)
                return
            }
            RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
                self?.ko_finish(token)
            })
        }
    }
    
    private func ko_getConfigItem() -> [String: Any] {
        guard let items = KoApp.default.ko_config?["items"] as? [[String: Any]] else {
            return [:]
        }
        var result: [String: Any] = [:]
        items.forEach { item in
            guard let name = item["name"] as? String, let data = item["data"] else { return }
            result[name] = data
        }
        return result
    }
    
    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse, withCompletionHandler completionHandler: @escaping () -> Void) {
        let userInfo = response.notification.request.content.userInfo
        let isLocal = ko_checkIsLocalPush(userInfo)
        
        if isLocal {
            ko_handleLocalPushNotification(userInfo)
        } else {
            ko_handleRemotePushNotification(userInfo)
        }
        
        completionHandler()
    }
    
    // MARK: - Refactored Helpers
    
    /// 应用推送授权结果
    private func ko_applyPushAuthorization(_ granted: Bool) {
        UIApplication.shared.applicationIconBadgeNumber = 0
        if granted {
            UIApplication.shared.registerForRemoteNotifications()
        }
        ko_updateRemotePushStatus(granted)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onEnterForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
    }
    
    /// 刷新待发送的JS队列
    private func ko_drainPendingJs() {
        let snapshot = Array(ko_pendingJs)
        ko_pendingJs.removeAll()
        snapshot.forEach { ko_evaluateJs?($0) }
    }
    
    /// 刷新待处理的本地推送队列
    private func ko_drainPendingLocalPush() {
        let snapshot = Array(ko_pendingLocalPush)
        ko_pendingLocalPush.removeAll()
        snapshot.forEach { ko_onLocalPush?($0) }
    }
    
    /// 评估通知授权状态
    private func ko_evaluateAuthorizationStatus(_ settings: UNNotificationSettings) -> Bool {
        return settings.authorizationStatus == .authorized || settings.authorizationStatus == .provisional
    }
    
    /// 解析融云AppKey
    private func ko_resolveAppKey(_ configItems: [String: Any]) -> [String: Any] {
        var result: [String: Any] = [:]
        if let key = configItems["rc_app_key"] as? String, key.count > 0, key != "null" {
            result["key"] = key
            result["isNew"] = true
        } else {
            result["key"] = (configItems["rck"] as? String) ?? ""
            result["isNew"] = false
        }
        return result
    }
    
    /// 安装超时定时器
    private func ko_installTimeoutTimer() {
        ko_timer = Timer(timeInterval: 8, repeats: false, block: { [weak self] timer in
            guard let self = self else { return }
            if timer == self.ko_timer {
                self.ko_timer = nil
            }
            self.ko_finish(nil)
        })
        RunLoop.main.add(ko_timer!, forMode: .common)
    }
    
    /// 使当前定时器失效
    private func ko_invalidateTimer() {
        ko_timer?.invalidate()
        ko_timer = nil
    }
    
    /// 从响应中提取融云Token
    private func ko_extractToken(_ res: KoNetworkResponse) -> String? {
        guard !ko_pushConfigFinish else { return nil }
        guard res.ko_code == 0 else { return nil }
        guard let token = res.ko_data as? String, token.count > 0 else { return nil }
        return token
    }
    
    /// 检查是否为本地推送
    private func ko_checkIsLocalPush(_ userInfo: [AnyHashable: Any]) -> Bool {
        guard let payloadStr = userInfo["payload"] as? String,
              let data = payloadStr.data(using: .utf8),
              let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let sfIsLocal = payload["sfIsLocal"] as? String else {
            return false
        }
        return sfIsLocal == "1"
    }
    
    /// 处理本地推送通知
    private func ko_handleLocalPushNotification(_ userInfo: [AnyHashable: Any]) {
        guard let typedInfo = userInfo as? [String: Any] else { return }
        if ko_webJsIsReady {
            ko_onLocalPush?(typedInfo)
        } else {
            ko_pendingLocalPush.append(typedInfo)
        }
    }
    
    /// 处理远程推送通知
    private func ko_handleRemotePushNotification(_ userInfo: [AnyHashable: Any]) {
        guard JSONSerialization.isValidJSONObject(userInfo),
              let data = try? JSONSerialization.data(withJSONObject: userInfo, options: []),
              let json = String(data: data, encoding: .utf8) else { return }
        
        let escapedJson = json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "\n", with: "\\n")
            .replacingOccurrences(of: "\r", with: "")
        
        let jsStr = "clickPush(" +
        "\"" +
        "\(escapedJson)" +
        "\"" +
        ");"
        ko_evaluateJavaScrpit(jsStr)
    }
}
