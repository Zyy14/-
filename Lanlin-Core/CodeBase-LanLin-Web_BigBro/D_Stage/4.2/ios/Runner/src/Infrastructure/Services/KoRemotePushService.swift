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

    /// 融云连接上下文，聚合连接阶段所需数据
    fileprivate struct Ko_ConnectionContext {
        var appKey: String
        var usesNewField: Bool
        var areaRaw: String
    }

    public func ko_registerPush(networkClient: KoNetworkClient) {
        ko_networkClient = networkClient
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, _ in
            let steps: [(KoRemotePushService, Bool) -> Void] = [
                { svc, _ in UIApplication.shared.applicationIconBadgeNumber = 0 },
                { _, ok in
                    guard ok else { return }
                    UIApplication.shared.registerForRemoteNotifications()
                },
                { svc, ok in svc.ko_updateRemotePushStatus(ok) },
                { svc, _ in
                    NotificationCenter.default.addObserver(
                        svc,
                        selector: #selector(svc.ko_onEnterForeground),
                        name: UIApplication.willEnterForegroundNotification,
                        object: nil
                    )
                }
            ]
            DispatchQueue.main.async {
                steps.forEach { $0(self, granted) }
            }
        }
        center.delegate = self
    }

    public func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_drainPendingJavaScript()
        ko_drainPendingLocalPushes()
    }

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

    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        ko_evaluateJavaScript("updatePushStatus('" + (enable ? "1" : "0") + "');")
    }

    private func ko_evaluateJavaScript(_ text: String) {
        if ko_webJsIsReady {
            ko_evaluateJs?(text)
        } else {
            ko_pendingJs.append(text)
        }
    }

    public func ko_connect() {
        guard !ko_pushConfigFinish, !ko_isConnecting else { return }
        guard let ctx = ko_buildConnectionContext() else {
            ko_finish(nil)
            return
        }
        ko_isNewKey = ctx.usesNewField
        ko_isConnecting = true
        ko_startEightSecondTimeoutGuard()
        ko_initRongCloudSDK(with: ctx)
        ko_fetchRcTokenAndConnect(appKeyParameter: ko_isNewKey ? ctx.appKey : nil)
    }

    public func ko_finish(_ status: String?) {
        guard !ko_pushConfigFinish else { return }
        let teardown: () -> Void = {
            RCCoreClient.shared().disconnect()
        }
        ko_timer?.invalidate()
        ko_timer = nil
        teardown()
        let finishToken = status ?? ""
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            guard let self = self else { return }
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            self.ko_evaluateJavaScript("pushConfigFinish('" + finishToken + "');")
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
        let candidates: [(key: String, isNew: Bool)] = [("rc_app_key", true), ("rck", false)]
        for candidate in candidates {
            let val = (items[candidate.key] as? String) ?? ""
            guard !val.isEmpty, val != "null" else { continue }
            return (val, candidate.isNew)
        }
        return nil
    }

    func ko_configItemsMap() -> [String: Any] {
        guard let items = KoApp.default.ko_config?["items"] as? [[String: Any]] else { return [:] }
        return items.compactMap { item -> (String, Any)? in
            guard let name = item["name"] as? String, let data = item["data"] else { return nil }
            return (name, data)
        }.reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
    }

    func ko_applyRongCloudAreaCode(_ raw: String, to option: RCInitOption) {
        let areaTable: [String: RCAreaCode] = [
            "BJ": .BJ,
            "NA": .NA,
            "SG_B": .SG_B,
            "SA": .SA,
            "OMAN": .oman
        ]
        option.areaCode = areaTable[raw.uppercased()] ?? .SG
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

    func ko_fetchRcTokenAndConnect(appKeyParameter: String?) {
        var parameters = [String: String]()
        if let key = appKeyParameter {
            parameters["appKey"] = key
        }
        guard let client = ko_networkClient else {
            ko_finish(nil)
            return
        }
        client.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self else { return }
            guard !self.ko_pushConfigFinish,
                  res.ko_code == 0,
                  let token = res.ko_data as? String,
                  !token.isEmpty else {
                self.ko_finish(nil)
                return
            }
            RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
                self?.ko_finish(token)
            })
        }
    }

    /// 从配置构建融云连接上下文，appKey 无效时返回 nil
    func ko_buildConnectionContext() -> Ko_ConnectionContext? {
        let items = ko_configItemsMap()
        guard let resolved = ko_resolveRongCloudAppKey(from: items) else { return nil }
        let area = (items["rc_area_code"] as? String) ?? "SG"
        return Ko_ConnectionContext(appKey: resolved.appKey, usesNewField: resolved.usesRcAppKeyField, areaRaw: area)
    }

    /// 使用连接上下文初始化融云 SDK
    func ko_initRongCloudSDK(with ctx: Ko_ConnectionContext) {
        let option = RCInitOption()
        ko_applyRongCloudAreaCode(ctx.areaRaw, to: option)
        RCCoreClient.shared().initWithAppKey(ctx.appKey, option: option)
    }
}

// MARK: - Web 桥接队列

private extension KoRemotePushService {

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
        let extractFlag: ([AnyHashable: Any]) -> String? = { info in
            guard let payloadStr = info["payload"] as? String,
                  let data = payloadStr.data(using: .utf8),
                  let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                return nil
            }
            return payload["sfIsLocal"] as? String
        }
        return extractFlag(userInfo) == "1"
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
              let json = String(data: data, encoding: .utf8) else {
            return
        }
        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\""),
            ("\n", "\\n"),
            ("\r", "")
        ]
        let escaped = escapeRules.reduce(json) { result, rule in
            result.replacingOccurrences(of: rule.0, with: rule.1)
        }
        ko_evaluateJavaScript("clickPush(\"" + escaped + "\");")
    }
}

extension KoRemotePushService: KoRemotePushConnectingPort {
    public func ko_connectRemotePush() {
        ko_connect()
    }
}
