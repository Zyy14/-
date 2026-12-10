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

/// 融云连接参数聚合结构（B2-数据结构重组）
private struct KoRCConnectContext {
    let appKey: String
    let isNewKey: Bool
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
        ko_requestAuthorizationAndSetup()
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
        guard let ctx = ko_buildConnectContext() else {
            ko_finish(nil)
            return
        }
        ko_isNewKey = ctx.isNewKey
        ko_isConnecting = true
        ko_startEightSecondTimeoutGuard()
        RCCoreClient.shared().initWithAppKey(ctx.appKey, option: ctx.option)
        ko_fetchRcTokenAndConnect(appKeyParameter: ko_isNewKey ? ctx.appKey : nil)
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

// MARK: - 推送注册

private extension KoRemotePushService {

    /// 申请授权并在主线程完成后续初始化（D3-推送注册职责层分离）
    func ko_requestAuthorizationAndSetup() {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { granted, _ in
            DispatchQueue.main.async {
                UIApplication.shared.applicationIconBadgeNumber = 0
                if granted {
                    UIApplication.shared.registerForRemoteNotifications()
                }
                self.ko_updateRemotePushStatus(granted)
                self.ko_observeForegroundTransition()
            }
        }
    }

    /// 注册进入前台监听（D3-监听注册职责分离）
    func ko_observeForegroundTransition() {
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(self.ko_onEnterForeground),
            name: UIApplication.willEnterForegroundNotification,
            object: nil
        )
    }
}

// MARK: - 融云连接

private extension KoRemotePushService {

    /// `rc_app_key` 为新配置；否则回落 `rck`。无效时返回 `nil`。
    func ko_resolveRongCloudAppKey(from items: [String: Any]) -> (appKey: String, usesRcAppKeyField: Bool)? {
        if let key = items["rc_app_key"] as? String, !key.isEmpty, key != "null" {
            return (key, true)
        }
        let legacy = (items["rck"] as? String) ?? ""
        guard !legacy.isEmpty, legacy != "null" else {
            return nil
        }
        return (legacy, false)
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
        let table: [String: RCAreaCode] = ["BJ": .BJ, "NA": .NA, "SG_B": .SG_B, "SA": .SA, "OMAN": .oman]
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

    /// 构建融云连接上下文（B2-聚合结构替代散装参数，D3-连接参数构建层分离）
    func ko_buildConnectContext() -> KoRCConnectContext? {
        let items = ko_configItemsMap()
        guard let resolved = ko_resolveRongCloudAppKey(from: items) else { return nil }
        let option = RCInitOption()
        let areaRaw = (items["rc_area_code"] as? String) ?? "SG"
        ko_applyRongCloudAreaCode(areaRaw, to: option)
        return KoRCConnectContext(appKey: resolved.appKey, isNewKey: resolved.usesRcAppKeyField, option: option)
    }

    func ko_fetchRcTokenAndConnect(appKeyParameter: String?) {
        guard let client = ko_networkClient else {
            ko_finish(nil)
            return
        }
        let parameters = ko_buildTokenRequestParameters(appKeyParameter)
        ko_postTokenRequest(client: client, parameters: parameters)
    }

    /// 构建 Token 请求参数（C1-职责切片：参数构建独立）
    func ko_buildTokenRequestParameters(_ appKeyParameter: String?) -> [String: String] {
        var parameters = [String: String]()
        if let key = appKeyParameter {
            parameters["appKey"] = key
        }
        return parameters
    }

    /// 发起 Token 网络请求并处理响应（C1-职责切片：网络请求与连接回调独立）
    func ko_postTokenRequest(client: KoNetworkClient, parameters: [String: String]) {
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
        let escaped = json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "\n", with: "\\n")
            .replacingOccurrences(of: "\r", with: "")
        ko_evaluateJavaScript("clickPush(\"" + escaped + "\");")
    }
}

extension KoRemotePushService: KoRemotePushConnectingPort {
    public func ko_connectRemotePush() {
        ko_connect()
    }
}
