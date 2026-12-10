//
//  KoRemotePushService.swift
//  Runner
//
//  远程推送注册、融云连接与 Web 桥接（JS 注入 / 本地推送）。
//

import Foundation
import UIKit
import RongIMLibCore
import UserNotifications

public class KoRemotePushService: NSObject, UNUserNotificationCenterDelegate {

    public static let ko_shared = KoRemotePushService()

    private var ko_networkClient: KoNetworkClient?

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

    /* 原实现保留：
    public func ko_registerPush(networkClient: KoNetworkClient) {
        ko_networkClient = networkClient
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { granted, _ in
            DispatchQueue.main.async {
                UIApplication.shared.applicationIconBadgeNumber = 0
                if granted {
                    UIApplication.shared.registerForRemoteNotifications()
                }
                self.ko_updateRemotePushStatus(granted)
                NotificationCenter.default.addObserver(
                    self,
                    selector: #selector(self.ko_onEnterForeground),
                    name: UIApplication.willEnterForegroundNotification,
                    object: nil
                )
            }
        }
        UNUserNotificationCenter.current().delegate = self
    }
    */
    public func ko_registerPush(networkClient: KoNetworkClient) {
        ko_networkClient = networkClient
        UNUserNotificationCenter.current().delegate = self
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { [weak self] granted, _ in
            guard let self = self else { return }
            DispatchQueue.main.async {
                self.ko_applyAuthorizationResult(granted)
            }
        }
    }

    public func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_drainPendingJavaScript()
        ko_drainPendingLocalPushes()
    }

    /* 原实现保留：
    @objc private func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { settings in
            let granted =
                settings.authorizationStatus == .authorized ||
                settings.authorizationStatus == .provisional
            DispatchQueue.main.async {
                self.ko_updateRemotePushStatus(granted)
            }
        }
    }
    */
    @objc private func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            let statuses: [UNAuthorizationStatus] = [.authorized, .provisional]
            let isGranted = statuses.contains(settings.authorizationStatus)
            DispatchQueue.main.async {
                self?.ko_updateRemotePushStatus(isGranted)
            }
        }
    }

    /* 原实现保留：
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        ko_evaluateJavaScript("updatePushStatus('" + (enable ? "1" : "0") + "');")
    }
    */
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        let flag = enable ? "1" : "0"
        ko_evaluateJavaScript("updatePushStatus('" + flag + "');")
    }

    private func ko_evaluateJavaScript(_ text: String) {
        if ko_webJsIsReady {
            ko_evaluateJs?(text)
        } else {
            ko_pendingJs.append(text)
        }
    }

    /* 原实现保留：
    public func ko_connect() {
        guard !ko_pushConfigFinish, !ko_isConnecting else { return }
        let items = ko_configItemsMap()
        guard let resolved = ko_resolveRongCloudAppKey(from: items) else {
            ko_finish(nil)
            return
        }
        ko_isNewKey = resolved.usesRcAppKeyField
        ko_isConnecting = true
        ko_startEightSecondTimeoutGuard()
        let option = RCInitOption()
        let areaRaw = (items["rc_area_code"] as? String) ?? "SG"
        ko_applyRongCloudAreaCode(areaRaw, to: option)
        RCCoreClient.shared().initWithAppKey(resolved.appKey, option: option)
        ko_fetchRcTokenAndConnect(appKeyParameter: ko_isNewKey ? resolved.appKey : nil)
    }
    */
    public func ko_connect() {
        let blockable = ko_pushConfigFinish || ko_isConnecting
        guard !blockable else { return }

        let items = ko_configItemsMap()
        guard let resolved = ko_resolveRongCloudAppKey(from: items) else {
            ko_finish(nil)
            return
        }

        ko_isNewKey = resolved.usesRcAppKeyField
        ko_isConnecting = true
        ko_startEightSecondTimeoutGuard()

        ko_initRongCloudSDK(appKey: resolved.appKey, items: items)
        let paramKey: String? = ko_isNewKey ? resolved.appKey : nil
        ko_fetchRcTokenAndConnect(appKeyParameter: paramKey)
    }

    /* 原实现保留：
    public func ko_finish(_ status: String?) {
        guard !ko_pushConfigFinish else { return }
        ko_timer?.invalidate()
        ko_timer = nil
        RCCoreClient.shared().disconnect()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            guard let self = self else { return }
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            self.ko_evaluateJavaScript("pushConfigFinish('" + (status ?? "") + "');")
        }
    }
    */
    public func ko_finish(_ status: String?) {
        guard !ko_pushConfigFinish else { return }
        ko_invalidateTimer()
        RCCoreClient.shared().disconnect()
        let resolvedStatus = status ?? ""
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            guard let self = self else { return }
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            self.ko_evaluateJavaScript("pushConfigFinish('" + resolvedStatus + "');")
        }
    }

    public func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse,
        withCompletionHandler completionHandler: @escaping () -> Void
    ) {
        let userInfo = response.notification.request.content.userInfo
        if ko_isLocalPushNotification(userInfo), let dict = userInfo as? [String: Any] {
            ko_deliverOrQueueLocalPush(dict)
        } else {
            ko_deliverRemotePushClickAsJavaScript(userInfo)
        }
        completionHandler()
    }
}

// MARK: - 融云连接

private extension KoRemotePushService {

    /// `rc_app_key` 为新配置；否则回落 `rck`。无效时返回 `nil`。
    /* 原实现保留：
    func ko_resolveRongCloudAppKey(from items: [String: Any]) -> (appKey: String, usesRcAppKeyField: Bool)? {
        if let key = items["rc_app_key"] as? String, !key.isEmpty, key != "null" {
            return (key, true)
        }
        let legacy = (items["rck"] as? String) ?? ""
        guard !legacy.isEmpty, legacy != "null" else { return nil }
        return (legacy, false)
    }
    */
    func ko_resolveRongCloudAppKey(from items: [String: Any]) -> (appKey: String, usesRcAppKeyField: Bool)? {
        let candidates: [(key: String, isNew: Bool)] = [
            ("rc_app_key", true),
            ("rck", false)
        ]
        for candidate in candidates {
            let raw = (items[candidate.key] as? String) ?? ""
            if !raw.isEmpty && raw != "null" {
                return (raw, candidate.isNew)
            }
        }
        return nil
    }

    /* 原实现保留：
    func ko_configItemsMap() -> [String: Any] {
        guard let items = KoApp.default.ko_config?["items"] as? [[String: Any]] else { return [:] }
        var map = [String: Any]()
        for item in items {
            if let name = item["name"] as? String, let data = item["data"] {
                map[name] = data
            }
        }
        return map
    }
    */
    func ko_configItemsMap() -> [String: Any] {
        guard let items = KoApp.default.ko_config?["items"] as? [[String: Any]] else {
            return [:]
        }
        return items.reduce(into: [String: Any]()) { result, item in
            guard let name = item["name"] as? String, let data = item["data"] else { return }
            result[name] = data
        }
    }

    /* 原实现保留：
    func ko_applyRongCloudAreaCode(_ raw: String, to option: RCInitOption) {
        switch raw.uppercased() {
        case "BJ": option.areaCode = .BJ
        case "NA": option.areaCode = .NA
        case "SG_B": option.areaCode = .SG_B
        case "SA": option.areaCode = .SA
        case "OMAN": option.areaCode = .oman
        default: option.areaCode = .SG
        }
    }
    */
    func ko_applyRongCloudAreaCode(_ raw: String, to option: RCInitOption) {
        let upper = raw.uppercased()
        let matched = ko_areaCodeFor(upper)
        option.areaCode = matched
    }

    func ko_areaCodeFor(_ upper: String) -> RCAreaCode {
        if upper == "BJ" { return .BJ }
        if upper == "NA" { return .NA }
        if upper == "SG_B" { return .SG_B }
        if upper == "SA" { return .SA }
        if upper == "OMAN" { return .oman }
        return .SG
    }

    /* 原实现保留：
    func ko_startEightSecondTimeoutGuard() {
        ko_timer = Timer(timeInterval: 8, repeats: false, block: { [weak self] timer in
            guard let self = self else { return }
            if timer == self.ko_timer { self.ko_timer = nil }
            self.ko_finish(nil)
        })
        if let t = ko_timer { RunLoop.main.add(t, forMode: .common) }
    }
    */
    func ko_startEightSecondTimeoutGuard() {
        let t = ko_makeTimeoutTimer()
        ko_timer = t
        RunLoop.main.add(t, forMode: .common)
    }

    /// 创建8秒超时 Timer
    func ko_makeTimeoutTimer() -> Timer {
        return Timer(timeInterval: 8, repeats: false) { [weak self] fired in
            guard let self = self else { return }
            if fired == self.ko_timer {
                self.ko_timer = nil
            }
            self.ko_finish(nil)
        }
    }

    func ko_invalidateTimer() {
        ko_timer?.invalidate()
        ko_timer = nil
    }

    /* 原实现保留：
    func ko_fetchRcTokenAndConnect(appKeyParameter: String?) {
        var parameters = [String: String]()
        if let key = appKeyParameter { parameters["appKey"] = key }
        guard let client = ko_networkClient else { ko_finish(nil); return }
        client.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self else { return }
            guard !self.ko_pushConfigFinish, res.ko_code == 0,
                  let token = res.ko_data as? String, !token.isEmpty else {
                self.ko_finish(nil)
                return
            }
            RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
                self?.ko_finish(token)
            })
        }
    }
    */
    func ko_fetchRcTokenAndConnect(appKeyParameter: String?) {
        guard let client = ko_networkClient else {
            ko_finish(nil)
            return
        }
        let parameters = ko_buildTokenRequestParameters(appKey: appKeyParameter)
        client.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self else { return }
            self.ko_handleTokenResponse(res)
        }
    }

    /// 构造 Token 请求参数
    func ko_buildTokenRequestParameters(appKey: String?) -> [String: String] {
        guard let key = appKey else { return [:] }
        return ["appKey": key]
    }

    /// 处理 Token 响应并发起融云连接
    func ko_handleTokenResponse(_ res: KoNetworkResponse) {
        let tokenStr = res.ko_data as? String
        let isValid = !ko_pushConfigFinish && res.ko_code == 0 && !(tokenStr ?? "").isEmpty
        guard isValid, let token = tokenStr else {
            ko_finish(nil)
            return
        }
        RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
            self?.ko_finish(token)
        })
    }

    /// 初始化融云 SDK
    func ko_initRongCloudSDK(appKey: String, items: [String: Any]) {
        let option = RCInitOption()
        let areaRaw = (items["rc_area_code"] as? String) ?? "SG"
        ko_applyRongCloudAreaCode(areaRaw, to: option)
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
    }

    /// 处理授权回调：重置角标、注册推送、更新状态、监听前台
    func ko_applyAuthorizationResult(_ granted: Bool) {
        UIApplication.shared.applicationIconBadgeNumber = 0
        if granted {
            UIApplication.shared.registerForRemoteNotifications()
        }
        ko_updateRemotePushStatus(granted)
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_onEnterForeground),
            name: UIApplication.willEnterForegroundNotification,
            object: nil
        )
    }
}

// MARK: - Web 桥接队列

private extension KoRemotePushService {

    /* 原实现保留：
    func ko_drainPendingJavaScript() {
        let pending = ko_pendingJs
        ko_pendingJs.removeAll()
        pending.forEach { ko_evaluateJs?($0) }
    }
    */
    func ko_drainPendingJavaScript() {
        let snapshot = ko_pendingJs
        ko_pendingJs = []
        snapshot.forEach { ko_evaluateJs?($0) }
    }

    /* 原实现保留：
    func ko_drainPendingLocalPushes() {
        let pending = ko_pendingLocalPush
        ko_pendingLocalPush.removeAll()
        pending.forEach { ko_onLocalPush?($0) }
    }
    */
    func ko_drainPendingLocalPushes() {
        let snapshot = ko_pendingLocalPush
        ko_pendingLocalPush = []
        snapshot.forEach { ko_onLocalPush?($0) }
    }

    /* 原实现保留：
    func ko_isLocalPushNotification(_ userInfo: [AnyHashable: Any]) -> Bool {
        guard let payloadStr = userInfo["payload"] as? String,
              let data = payloadStr.data(using: .utf8),
              let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let flag = payload["sfIsLocal"] as? String else {
            return false
        }
        return flag == "1"
    }
    */
    func ko_isLocalPushNotification(_ userInfo: [AnyHashable: Any]) -> Bool {
        return ko_extractLocalFlag(from: userInfo) == "1"
    }

    /// 从 userInfo 解析 payload 中的 sfIsLocal 字段
    func ko_extractLocalFlag(from userInfo: [AnyHashable: Any]) -> String? {
        guard let payloadStr = userInfo["payload"] as? String,
              let data = payloadStr.data(using: .utf8),
              let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        return payload["sfIsLocal"] as? String
    }

    func ko_deliverOrQueueLocalPush(_ userInfo: [String: Any]) {
        if ko_webJsIsReady {
            ko_onLocalPush?(userInfo)
        } else {
            ko_pendingLocalPush.append(userInfo)
        }
    }

    /* 原实现保留：
    func ko_deliverRemotePushClickAsJavaScript(_ userInfo: [AnyHashable: Any]) {
        guard JSONSerialization.isValidJSONObject(userInfo),
              let data = try? JSONSerialization.data(withJSONObject: userInfo, options: []),
              let json = String(data: data, encoding: .utf8) else { return }
        let escaped = json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "\n", with: "\\n")
            .replacingOccurrences(of: "\r", with: "")
        ko_evaluateJavaScript("clickPush(\"" + escaped + "\");")
    }
    */
    func ko_deliverRemotePushClickAsJavaScript(_ userInfo: [AnyHashable: Any]) {
        guard let escaped = ko_serializeAndEscapeUserInfo(userInfo) else { return }
        ko_evaluateJavaScript("clickPush(\"" + escaped + "\");")
    }

    /// 将 userInfo 序列化为 JSON 并完成转义
    func ko_serializeAndEscapeUserInfo(_ userInfo: [AnyHashable: Any]) -> String? {
        guard JSONSerialization.isValidJSONObject(userInfo),
              let data = try? JSONSerialization.data(withJSONObject: userInfo, options: []),
              let json = String(data: data, encoding: .utf8) else {
            return nil
        }
        return json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "\n", with: "\\n")
            .replacingOccurrences(of: "\r", with: "")
    }
}

extension KoRemotePushService: KoRemotePushConnectingPort {
    public func ko_connectRemotePush() {
        ko_connect()
    }
}
