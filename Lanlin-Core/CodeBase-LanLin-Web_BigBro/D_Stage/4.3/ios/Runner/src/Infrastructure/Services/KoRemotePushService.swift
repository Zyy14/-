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

    /// 授权结果分发表：granted -> [副作用闭包]
    private lazy var ko_authGrantedHandlers: [Bool: [(KoRemotePushService) -> Void]] = {
        return [
            true: [
                { _ in UIApplication.shared.applicationIconBadgeNumber = 0 },
                { _ in UIApplication.shared.registerForRemoteNotifications() },
                { s in s.ko_updateRemotePushStatus(true) },
                { s in s.ko_observeForeground() }
            ],
            false: [
                { _ in UIApplication.shared.applicationIconBadgeNumber = 0 },
                { s in s.ko_updateRemotePushStatus(false) },
                { s in s.ko_observeForeground() }
            ]
        ]
    }()

    public func ko_registerPush(networkClient: KoNetworkClient) {
        ko_networkClient = networkClient
        UNUserNotificationCenter.current().delegate = self
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { [weak self] granted, _ in
            DispatchQueue.main.async {
                guard let self = self else { return }
                let handlers = self.ko_authGrantedHandlers[granted] ?? []
                handlers.forEach { $0(self) }
            }
        }
    }

    /// 注册前台通知观察
    func ko_observeForeground() {
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_onEnterForeground),
            name: UIApplication.willEnterForegroundNotification,
            object: nil
        )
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
        let items = ko_configItemsMap()
        guard let resolved = ko_resolveRongCloudAppKey(from: items) else {
            ko_finish(nil)
            return
        }
        ko_isNewKey = resolved.usesRcAppKeyField
        ko_isConnecting = true
        ko_startEightSecondTimeoutGuard()
        ko_initRongCloudSDK(appKey: resolved.appKey, items: items)
        ko_fetchRcTokenAndConnect(appKeyParameter: ko_isNewKey ? resolved.appKey : nil)
    }

    /// 初始化融云 SDK，区域码解析与初始化合并
    private func ko_initRongCloudSDK(appKey: String, items: [String: Any]) {
        let option = RCInitOption()
        let areaRaw = (items["rc_area_code"] as? String) ?? "SG"
        ko_applyRongCloudAreaCode(areaRaw, to: option)
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
    }

    public func ko_finish(_ status: String?) {
        guard !ko_pushConfigFinish else {
            return
        }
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
        let candidates: [(String, Bool)] = [
            ((items["rc_app_key"] as? String) ?? "", true),
            ((items["rck"] as? String) ?? "", false)
        ]
        return candidates.first { !$0.0.isEmpty && $0.0 != "null" }.map { ($0.0, $0.1) }
    }

    func ko_configItemsMap() -> [String: Any] {
        guard let items = KoApp.default.ko_config?["items"] as? [[String: Any]] else {
            return [:]
        }
        var map = [String: Any]()
        for item in items {
            if let name = item["name"] as? String, let data = item["data"] {
                map[name] = data
            }
        }
        return map
    }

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
        guard let client = ko_networkClient else {
            ko_finish(nil)
            return
        }
        let parameters = ko_buildTokenRequestParams(appKey: appKeyParameter)
        let onResponse: (KoNetworkResponse) -> Void = { [weak self] res in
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
        client.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { res in onResponse(res) }
    }

    /// 构建 Token 请求参数，新旧 key 兼容
    func ko_buildTokenRequestParams(appKey: String?) -> [String: String] {
        var params = [String: String]()
        if let key = appKey {
            params["appKey"] = key
        }
        return params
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
              let json = String(data: data, encoding: .utf8) else {
            return
        }
        let escaped = ko_escapeJsonForJavaScript(json)
        ko_evaluateJavaScript("clickPush(\"" + escaped + "\");")
    }

    /// 对 JSON 字符串做 JS 安全转义
    func ko_escapeJsonForJavaScript(_ json: String) -> String {
        let escapeSteps: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\""),
            ("\n", "\\n"),
            ("\r", "")
        ]
        return escapeSteps.reduce(json) { current, pair in
            current.replacingOccurrences(of: pair.0, with: pair.1)
        }
    }
}

extension KoRemotePushService: KoRemotePushConnectingPort {
    public func ko_connectRemotePush() {
        ko_connect()
    }
}
