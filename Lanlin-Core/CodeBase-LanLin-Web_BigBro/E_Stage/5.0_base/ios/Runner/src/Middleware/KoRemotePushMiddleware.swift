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
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { [weak self] granted, _ in
            DispatchQueue.main.async {
                guard let self = self else { return }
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

    // MARK: - Web JS Ready

    func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_drainPendingJavaScript()
        ko_drainPendingLocalPushes()
    }

    // MARK: - Foreground Observer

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

        ko_isNewKey = resolved.usesRcAppKeyField
        ko_isConnecting = true
        ko_startEightSecondTimeoutGuard()

        let option = RCInitOption()
        let areaRaw = (items["rc_area_code"] as? String) ?? "SG"
        ko_applyRongCloudAreaCode(areaRaw, to: option)
        RCCoreClient.shared().initWithAppKey(resolved.appKey, option: option)

        ko_fetchRcTokenAndConnect(appKeyParameter: ko_isNewKey ? resolved.appKey : nil)
    }

    func ko_finish(_ status: String?) {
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
        var parameters = [String: String]()
        if let key = appKeyParameter {
            parameters["appKey"] = key
        }
        guard let client = ko_network else {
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
            RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] userId in
                self?.ko_finish(token)
            }, error: { [weak self] errorCode in
                self?.ko_finish(nil)
            })
        }
    }
}

// MARK: - Web Bridge Queue

private extension KoRemotePushMiddleware {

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
              let payload = KoJSONAdapter.ko_toDictFromData(data),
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
        guard let data = KoJSONAdapter.ko_toData(userInfo),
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

extension KoRemotePushMiddleware: KoRemotePushConnecting {}
