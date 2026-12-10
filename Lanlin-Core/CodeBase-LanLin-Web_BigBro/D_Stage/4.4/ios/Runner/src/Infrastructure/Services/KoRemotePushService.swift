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

/// 融云连接上下文，聚合一次连接所需的全部参数
private struct KoRcConnectContext {
    let appKey: String
    let usesNewField: Bool
    let option: RCInitOption
}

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

    public func ko_registerPush(networkClient: KoNetworkClient) {
        
        ko_networkClient = networkClient
        UNUserNotificationCenter.current().delegate = self
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { [weak self] granted, _ in
            DispatchQueue.main.async {
                self?.ko_applyAuthorizationResult(granted)
            }
        }
    }

    public func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_flushPendingQueues()
    }

    @objc private func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            let granted =
                settings.authorizationStatus == .authorized ||
                settings.authorizationStatus == .provisional
            DispatchQueue.main.async {
                self?.ko_updateRemotePushStatus(granted)
            }
        }
    }

    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        ko_evaluateJavaScript("updatePushStatus('" + (enable ? "1" : "0") + "');")
    }

    private func ko_evaluateJavaScript(_ text: String) {
        guard ko_webJsIsReady else {
            ko_pendingJs.append(text)
            return
        }
        ko_evaluateJs?(text)
    }

    public func ko_connect() {
        
        guard !ko_pushConfigFinish, !ko_isConnecting else { return }
        guard let ctx = ko_buildConnectContext() else {
            ko_finish(nil)
            return
        }
        ko_isNewKey = ctx.usesNewField
        ko_isConnecting = true
        ko_startEightSecondTimeoutGuard()
        RCCoreClient.shared().initWithAppKey(ctx.appKey, option: ctx.option)
        ko_fetchRcTokenAndConnect(appKeyParameter: ko_isNewKey ? ctx.appKey : nil)
    }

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
    func ko_resolveRongCloudAppKey(from items: [String: Any]) -> (appKey: String, usesRcAppKeyField: Bool)? {
        
        let candidates: [(String, Bool)] = [("rc_app_key", true), ("rck", false)]
        return candidates.compactMap { (field, isNew) -> (appKey: String, usesRcAppKeyField: Bool)? in
            guard let val = items[field] as? String, !val.isEmpty, val != "null" else { return nil }
            return (val, isNew)
        }.first
    }

    func ko_configItemsMap() -> [String: Any] {
        guard let items = KoApp.default.ko_config?["items"] as? [[String: Any]] else {
            return [:]
        }
        return items.reduce(into: [String: Any]()) { acc, item in
            if let name = item["name"] as? String, let data = item["data"] {
                acc[name] = data
            }
        }
    }

    func ko_applyRongCloudAreaCode(_ raw: String, to option: RCInitOption) {
        
        let table: [String: RCAreaCode] = [
            "BJ": .BJ, "NA": .NA, "SG_B": .SG_B, "SA": .SA, "OMAN": .oman
        ]
        option.areaCode = table[raw.uppercased()] ?? .SG
    }

    func ko_startEightSecondTimeoutGuard() {
        ko_timer = Timer(timeInterval: 8, repeats: false, block: { [weak self] timer in
            guard let self = self else { return }
            if timer == self.ko_timer {
                self.ko_timer = nil
            }
            self.ko_finish(nil)
        })
        if let t = ko_timer {
            RunLoop.main.add(t, forMode: .common)
        }
    }

    /// 从配置中构建融云连接上下文，失败返回 nil
    func ko_buildConnectContext() -> KoRcConnectContext? {
        let items = ko_configItemsMap()
        guard let resolved = ko_resolveRongCloudAppKey(from: items) else { return nil }
        let option = RCInitOption()
        let areaRaw = (items["rc_area_code"] as? String) ?? "SG"
        ko_applyRongCloudAreaCode(areaRaw, to: option)
        return KoRcConnectContext(appKey: resolved.appKey, usesNewField: resolved.usesRcAppKeyField, option: option)
    }

    func ko_fetchRcTokenAndConnect(appKeyParameter: String?) {
        
        guard let client = ko_networkClient else {
            ko_finish(nil)
            return
        }
        let parameters = appKeyParameter.map { ["appKey": $0] } ?? [String: String]()
        client.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self else { return }
            let token = res.ko_data as? String ?? ""
            let valid = !self.ko_pushConfigFinish && res.ko_code == 0 && !token.isEmpty
            guard valid else {
                self.ko_finish(nil)
                return
            }
            RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
                self?.ko_finish(token)
            })
        }
    }
}

// MARK: - Web 桥接队列

private extension KoRemotePushService {

    /// 注册授权结果的门面处理：重置角标、条件注册APNs、同步推送状态、绑定前台监听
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

    /// 统一 flush 入口，批量投递 JS 队列与本地推送队列
    func ko_flushPendingQueues() {
        ko_drainPendingJavaScript()
        ko_drainPendingLocalPushes()
    }

    func ko_drainPendingJavaScript() {
        let pending = ko_pendingJs
        ko_pendingJs.removeAll()
        pending.forEach { ko_evaluateJs?($0) }
    }

    func ko_drainPendingLocalPushes() {
        let pending = ko_pendingLocalPush
        ko_pendingLocalPush.removeAll()
        pending.forEach { ko_onLocalPush?($0) }
    }

    func ko_isLocalPushNotification(_ userInfo: [AnyHashable: Any]) -> Bool {
        guard let payloadStr = userInfo["payload"] as? String,
              let data = payloadStr.data(using: .utf8),
              let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let flag = payload["sfIsLocal"] as? String else {
            return false
        }
        return flag == "1"
    }

    func ko_deliverOrQueueLocalPush(_ userInfo: [String: Any]) {
        if ko_webJsIsReady {
            ko_onLocalPush?(userInfo)
        } else {
            ko_pendingLocalPush.append(userInfo)
        }
    }

    func ko_deliverRemotePushClickAsJavaScript(_ userInfo: [AnyHashable: Any]) {
        
        guard JSONSerialization.isValidJSONObject(userInfo),
              let data = try? JSONSerialization.data(withJSONObject: userInfo, options: []),
              let raw = String(data: data, encoding: .utf8) else {
            return
        }
        let escaped = ko_escapeJsonStringForJS(raw)
        ko_evaluateJavaScript("clickPush(\"" + escaped + "\");")
    }

    /// 将 JSON 字符串转义为可嵌入 JS 双引号字符串的形式
    func ko_escapeJsonStringForJS(_ json: String) -> String {
        let rules: [(String, String)] = [
            ("\\", "\\\\"), ("\"", "\\\""), ("\n", "\\n"), ("\r", "")
        ]
        return rules.reduce(json) { result, rule in
            result.replacingOccurrences(of: rule.0, with: rule.1)
        }
    }
}

extension KoRemotePushService: KoRemotePushConnectingPort {
    public func ko_connectRemotePush() {
        ko_connect()
    }
}
