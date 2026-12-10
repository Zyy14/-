import Foundation
import UIKit
import RongIMLibCore
import UserNotifications

public class KoRemotePushMiddleware: NSObject, KoMiddlewareProtocol, UNUserNotificationCenterDelegate {

    static let ko_shared = KoRemotePushMiddleware()

    var ko_pushConfigFinish = false
    var ko_evaluateJs: ((String) -> Void)?
    var ko_onLocalPush: (([String: Any]) -> Void)?
    var ko_remotePushEnable = false
    var ko_network: KoNetworkMiddleware?

    private var ko_timer: Timer?
    private var ko_isNewKey = false
    private var ko_isConnecting = false
    private var ko_pendingJs: [String] = []
    private var ko_webJsIsReady = false
    private var ko_pendingLocalPush: [[String: Any]] = []

    // MARK: - KoMiddlewareProtocol

    func ko_handle(action: KoAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        next(action)
    }

    // MARK: - Push Registration

    func ko_registerPush(networkMiddleware: KoNetworkMiddleware) {
        ko_network = networkMiddleware
        let center = UNUserNotificationCenter.current()
        center.delegate = self
        center.requestAuthorization(options: [.alert, .sound]) { [weak self] granted, _ in
            DispatchQueue.main.async {
                guard let self = self else { return }
                UIApplication.shared.applicationIconBadgeNumber = 0
                let activateRemote: () -> Void = granted
                    ? { UIApplication.shared.registerForRemoteNotifications() }
                    : {}
                activateRemote()
                self.ko_updateRemotePushStatus(granted)
                NotificationCenter.default.addObserver(
                    self,
                    selector: #selector(self.ko_onEnterForeground),
                    name: UIApplication.willEnterForegroundNotification,
                    object: nil
                )
            }
        }
    }

    // MARK: - Web JS Ready

    func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_drainPendingJavaScript()
        ko_drainPendingLocalPushes()
    }

    // MARK: - Foreground Observer

    @objc private func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            let acceptable: Set<UNAuthorizationStatus> = [.authorized, .provisional]
            let granted = acceptable.contains(settings.authorizationStatus)
            DispatchQueue.main.async {
                self?.ko_updateRemotePushStatus(granted)
            }
        }
    }

    // MARK: - Push Status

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

    // MARK: - RongCloud Connection

    func ko_connect() {
        guard !ko_pushConfigFinish, !ko_isConnecting else {
            return
        }

        let items = ko_configItemsMap()
        guard let resolved = ko_resolveRongCloudAppKey(from: items) else {
            ko_finish(nil)
            return
        }

        // flip connection state and arm the timeout watchdog
        func beginAttempt() {
            ko_isConnecting = true
            ko_isNewKey = resolved.usesRcAppKeyField
            ko_startEightSecondTimeoutGuard()
        }

        // configure and boot the RongCloud client for the resolved key
        func bootClient() {
            let option = RCInitOption()
            ko_applyRongCloudAreaCode((items["rc_area_code"] as? String) ?? "SG", to: option)
            RCCoreClient.shared().initWithAppKey(resolved.appKey, option: option)
        }

        beginAttempt()
        bootClient()
        ko_fetchRcTokenAndConnect(appKeyParameter: resolved.usesRcAppKeyField ? resolved.appKey : nil)
    }

    func ko_finish(_ status: String?) {
        if ko_pushConfigFinish {
            return
        }
        ko_timer?.invalidate()
        ko_timer = nil
        RCCoreClient.shared().disconnect()

        let payload = status ?? ""
        let finalize: () -> Void = { [weak self] in
            guard let self = self else { return }
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            self.ko_evaluateJavaScript("pushConfigFinish('" + payload + "');")
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5, execute: finalize)
    }

    func ko_connectRemotePush() {
        ko_connect()
    }

    // MARK: - UNUserNotificationCenterDelegate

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

// MARK: - RongCloud Helpers

private extension KoRemotePushMiddleware {

    func ko_resolveRongCloudAppKey(from items: [String: Any]) -> (appKey: String, usesRcAppKeyField: Bool)? {
        let rawModern = (items["rc_app_key"] as? String) ?? ""
        let modernUsable = !rawModern.isEmpty && rawModern != "null"
        if modernUsable {
            return (rawModern, true)
        }
        let rawLegacy = (items["rck"] as? String) ?? ""
        let legacyUsable = !rawLegacy.isEmpty && rawLegacy != "null"
        return legacyUsable ? (rawLegacy, false) : nil
    }

    func ko_configItemsMap() -> [String: Any] {
        guard let entries = KoApp.default.ko_config?["items"] as? [[String: Any]] else {
            return [:]
        }
        var table = [String: Any]()
        var cursor = 0
        while cursor < entries.count {
            let entry = entries[cursor]
            cursor += 1
            guard let name = entry["name"] as? String, let payload = entry["data"] else {
                continue
            }
            table[name] = payload
        }
        return table
    }

    func ko_applyRongCloudAreaCode(_ raw: String, to option: RCInitOption) {
        let code = raw.uppercased()
        if code == "BJ" {
            option.areaCode = .BJ
        } else if code == "NA" {
            option.areaCode = .NA
        } else if code == "SG_B" {
            option.areaCode = .SG_B
        } else if code == "SA" {
            option.areaCode = .SA
        } else if code == "OMAN" {
            option.areaCode = .oman
        } else {
            option.areaCode = .SG
        }
    }

    func ko_startEightSecondTimeoutGuard() {
        let watchdog = Timer(timeInterval: 8, repeats: false) { [weak self] firedTimer in
            guard let self = self else { return }
            if self.ko_timer === firedTimer {
                self.ko_timer = nil
            }
            self.ko_finish(nil)
        }
        ko_timer = watchdog
        RunLoop.main.add(watchdog, forMode: .common)
    }

    func ko_fetchRcTokenAndConnect(appKeyParameter: String?) {
        guard let client = ko_network else {
            ko_finish(nil)
            return
        }
        let parameters: [String: String] = appKeyParameter.map { ["appKey": $0] } ?? [:]
        client.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self, !self.ko_pushConfigFinish else {
                return
            }
            let candidate = res.ko_data as? String
            let accepted = res.ko_code == 0 && (candidate?.isEmpty == false)
            guard accepted, let token = candidate else {
                self.ko_finish(nil)
                return
            }
            RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
                self?.ko_finish(token)
            }, error: { [weak self] _ in
                self?.ko_finish(nil)
            })
        }
    }
}

// MARK: - Web Bridge Queue

private extension KoRemotePushMiddleware {

    func ko_drainPendingJavaScript() {
        let snapshot = ko_pendingJs
        ko_pendingJs.removeAll()
        var index = 0
        while index < snapshot.count {
            ko_evaluateJs?(snapshot[index])
            index += 1
        }
    }

    func ko_drainPendingLocalPushes() {
        let snapshot = ko_pendingLocalPush
        ko_pendingLocalPush.removeAll()
        for payload in snapshot {
            ko_onLocalPush?(payload)
        }
    }

    func ko_isLocalPushNotification(_ userInfo: [AnyHashable: Any]) -> Bool {
        let payloadString = userInfo["payload"] as? String
        let payloadData = payloadString?.data(using: .utf8)
        let decoded = payloadData.flatMap { KoJSONAdapter.ko_toDictFromData($0) }
        let flag = decoded?["sfIsLocal"] as? String
        return flag == "1"
    }

    func ko_deliverOrQueueLocalPush(_ userInfo: [String: Any]) {
        guard ko_webJsIsReady else {
            ko_pendingLocalPush.append(userInfo)
            return
        }
        ko_onLocalPush?(userInfo)
    }

    func ko_deliverRemotePushClickAsJavaScript(_ userInfo: [AnyHashable: Any]) {
        guard let data = KoJSONAdapter.ko_toData(userInfo),
              let json = String(data: data, encoding: .utf8) else {
            return
        }
        var escaped = ""
        for character in json {
            if character == "\r" {
                continue
            }
            if character == "\\" {
                escaped += "\\\\"
            } else if character == "\"" {
                escaped += "\\\""
            } else if character == "\n" {
                escaped += "\\n"
            } else {
                escaped.append(character)
            }
        }
        ko_evaluateJavaScript("clickPush(\"" + escaped + "\");")
    }
}

extension KoRemotePushMiddleware: KoRemotePushConnecting {}
