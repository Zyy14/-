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
                self?.ko_onAuthorizationDetermined(granted)
            }
        }
    }

    // 处理通知授权结果并注册前台监听
    private func ko_onAuthorizationDetermined(_ granted: Bool) {
        if granted {
            UIApplication.shared.registerForRemoteNotifications()
        }
        UIApplication.shared.applicationIconBadgeNumber = 0
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_onEnterForeground),
            name: UIApplication.willEnterForegroundNotification,
            object: nil
        )
        ko_updateRemotePushStatus(granted)
    }

    // MARK: - Web JS Ready

    func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_drainPendingLocalPushes()
        ko_drainPendingJavaScript()
    }

    // MARK: - Foreground Observer

    @objc private func ko_onEnterForeground() {
        ko_checkCurrentNotificationStatus { [weak self] isEnabled in
            self?.ko_updateRemotePushStatus(isEnabled)
        }
    }

    // 异步查询当前通知授权状态
    private func ko_checkCurrentNotificationStatus(handler: @escaping (Bool) -> Void) {
        UNUserNotificationCenter.current().getNotificationSettings { settings in
            let granted = settings.authorizationStatus == .authorized || settings.authorizationStatus == .provisional
            DispatchQueue.main.async {
                handler(granted)
            }
        }
    }

    // MARK: - Push Status

    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        ko_evaluateJavaScript("updatePushStatus('" + (enable ? "1" : "0") + "');")
    }

    private func ko_evaluateJavaScript(_ text: String) {
        if !ko_webJsIsReady {
            ko_pendingJs.append(text)
            return
        }
        ko_evaluateJs?(text)
    }

    // MARK: - RongCloud Connection

    func ko_connect() {
        if ko_pushConfigFinish || ko_isConnecting {
            return
        }

        let items = ko_configItemsMap()
        let appKeyResult = ko_resolveRongCloudAppKey(from: items)

        if appKeyResult == nil {
            ko_finish(nil)
            return
        }

        let appKey = appKeyResult!.appKey
        let usesNewField = appKeyResult!.usesRcAppKeyField

        ko_isNewKey = usesNewField
        ko_isConnecting = true

        let option = RCInitOption()
        ko_applyRongCloudAreaCode((items["rc_area_code"] as? String) ?? "SG", to: option)

        ko_startEightSecondTimeoutGuard()
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
        ko_fetchRcTokenAndConnect(appKeyParameter: usesNewField ? appKey : nil)
    }

    func ko_finish(_ status: String?) {
        if ko_pushConfigFinish {
            return
        }
        let jsText = "pushConfigFinish('" + (status ?? "") + "');"
        ko_timer?.invalidate()
        ko_timer = nil
        RCCoreClient.shared().disconnect()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            guard let self = self else { return }
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            self.ko_evaluateJavaScript(jsText)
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
        var candidateKey: String? = nil
        var fromNewField = false

        let rcAppKey = items["rc_app_key"] as? String
        if rcAppKey != nil && !rcAppKey!.isEmpty && rcAppKey! != "null" {
            candidateKey = rcAppKey
            fromNewField = true
        }

        if candidateKey == nil {
            let fallback = (items["rck"] as? String) ?? ""
            if !fallback.isEmpty && fallback != "null" {
                candidateKey = fallback
            }
        }

        guard let resolved = candidateKey else { return nil }
        return (resolved, fromNewField)
    }

    func ko_configItemsMap() -> [String: Any] {
        guard let items = KoApp.default.ko_config?["items"] as? [[String: Any]] else {
            return [:]
        }
        let pairs: [(String, Any)] = items.compactMap { entry in
            guard let name = entry["name"] as? String, let data = entry["data"] else { return nil }
            return (name, data)
        }
        return Dictionary(pairs, uniquingKeysWith: { _, latest in latest })
    }

    func ko_applyRongCloudAreaCode(_ raw: String, to option: RCInitOption) {
        let normalized = raw.uppercased()
        let regions = ["BJ", "NA", "SG_B", "SA", "OMAN"]
        let codes: [RCAreaCode] = [.BJ, .NA, .SG_B, .SA, .oman]
        guard let idx = regions.firstIndex(of: normalized) else {
            option.areaCode = .SG
            return
        }
        option.areaCode = codes[idx]
    }

    func ko_startEightSecondTimeoutGuard() {
        let t = Timer(timeInterval: 8, target: self, selector: #selector(ko_handleTimeoutFired(_:)), userInfo: nil, repeats: false)
        RunLoop.main.add(t, forMode: .common)
        ko_timer = t
    }

    // 超时守护定时器触发回调
    @objc func ko_handleTimeoutFired(_ timer: Timer) {
        if timer == ko_timer {
            ko_timer = nil
        }
        ko_finish(nil)
    }

    func ko_fetchRcTokenAndConnect(appKeyParameter: String?) {
        guard let client = ko_network else {
            ko_finish(nil)
            return
        }
        var parameters = [String: String]()
        if let key = appKeyParameter {
            parameters["appKey"] = key
        }
        client.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self else { return }
            if self.ko_pushConfigFinish {
                self.ko_finish(nil)
                return
            }
            guard res.ko_code == 0 else {
                self.ko_finish(nil)
                return
            }
            guard let token = res.ko_data as? String, !token.isEmpty else {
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
        while !ko_pendingJs.isEmpty {
            let script = ko_pendingJs.removeFirst()
            ko_evaluateJs?(script)
        }
    }

    func ko_drainPendingLocalPushes() {
        while !ko_pendingLocalPush.isEmpty {
            let payload = ko_pendingLocalPush.removeFirst()
            ko_onLocalPush?(payload)
        }
    }

    func ko_isLocalPushNotification(_ userInfo: [AnyHashable: Any]) -> Bool {
        guard let payloadStr = userInfo["payload"] as? String else { return false }
        guard let data = payloadStr.data(using: .utf8) else { return false }
        let payload = KoJSONAdapter.ko_toDictFromData(data)
        return (payload?["sfIsLocal"] as? String) == "1"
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
        var escaped: [Character] = []
        escaped.reserveCapacity(json.count)
        for ch in json {
            if ch == "\\" {
                escaped.append(contentsOf: "\\\\")
            } else if ch == "\"" {
                escaped.append(contentsOf: "\\\"")
            } else if ch == "\n" {
                escaped.append(contentsOf: "\\n")
            } else if ch == "\r" {
                continue
            } else {
                escaped.append(ch)
            }
        }
        ko_evaluateJavaScript("clickPush(\"" + String(escaped) + "\");")
    }
}

extension KoRemotePushMiddleware: KoRemotePushConnecting {}
