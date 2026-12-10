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
        UNUserNotificationCenter.current().delegate = self
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { [weak self] granted, _ in
            DispatchQueue.main.async {
                self?.ko_handleAuthorizationResult(granted)
            }
        }
    }

    /// 处理通知授权回调并注册前台观察
    private func ko_handleAuthorizationResult(_ granted: Bool) {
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

    // MARK: - Web JS Ready

    func ko_onWebJsReady() {
        ko_webJsIsReady = true
        ko_drainPendingJavaScript()
        ko_drainPendingLocalPushes()
    }

    // MARK: - Foreground Observer

    @objc private func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            let status = settings.authorizationStatus
            let granted = (status == .authorized) || (status == .provisional)
            DispatchQueue.main.async {
                self?.ko_updateRemotePushStatus(granted)
            }
        }
    }

    // MARK: - Push Status

    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        let flag = enable ? "1" : "0"
        ko_evaluateJavaScript("updatePushStatus('" + flag + "');")
    }

    private func ko_evaluateJavaScript(_ text: String) {
        guard ko_webJsIsReady else {
            ko_pendingJs.append(text)
            return
        }
        ko_evaluateJs?(text)
    }

    // MARK: - RongCloud Connection

    func ko_connect() {
        guard !ko_pushConfigFinish, !ko_isConnecting else {
            return
        }
        guard let context = ko_buildConnectionContext() else {
            ko_finish(nil)
            return
        }
        ko_isNewKey = (context["usesNewField"] as? Bool) ?? false
        ko_isConnecting = true
        ko_executeConnection(context)
    }

    /// 组装连接参数上下文
    private func ko_buildConnectionContext() -> [String: Any]? {
        let items = ko_configItemsMap()
        guard let resolved = ko_resolveRongCloudAppKey(from: items) else {
            return nil
        }
        var ctx = [String: Any]()
        ctx["appKey"] = resolved.appKey
        ctx["usesNewField"] = resolved.usesRcAppKeyField
        ctx["areaCode"] = (items["rc_area_code"] as? String) ?? "SG"
        return ctx
    }

    /// 根据上下文执行融云初始化与Token获取
    private func ko_executeConnection(_ context: [String: Any]) {
        ko_startEightSecondTimeoutGuard()
        let appKey = (context["appKey"] as? String) ?? ""
        let areaRaw = (context["areaCode"] as? String) ?? "SG"
        let option = RCInitOption()
        ko_applyRongCloudAreaCode(areaRaw, to: option)
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
        ko_fetchRcTokenAndConnect(appKeyParameter: ko_isNewKey ? appKey : nil)
    }

    func ko_finish(_ status: String?) {
        guard !ko_pushConfigFinish else {
            return
        }
        ko_teardownConnection()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            guard let self = self else { return }
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            self.ko_evaluateJavaScript("pushConfigFinish('" + (status ?? "") + "');")
        }
    }

    /// 释放定时器资源并断开IM连接
    private func ko_teardownConnection() {
        if let t = ko_timer {
            t.invalidate()
            ko_timer = nil
        }
        RCCoreClient.shared().disconnect()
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
        let candidates: [(String, Bool)] = [("rc_app_key", true), ("rck", false)]
        for pair in candidates {
            if let val = items[pair.0] as? String, !val.isEmpty, val != "null" {
                return (val, pair.1)
            }
        }
        return nil
    }

    func ko_configItemsMap() -> [String: Any] {
        guard let items = KoApp.default.ko_config?["items"] as? [[String: Any]] else {
            return [:]
        }
        var map = [String: Any]()
        items.forEach { item in
            guard let name = item["name"] as? String else { return }
            guard let data = item["data"] else { return }
            map[name] = data
        }
        return map
    }

    func ko_applyRongCloudAreaCode(_ raw: String, to option: RCInitOption) {
        let upper = raw.uppercased()
        if upper == "BJ" {
            option.areaCode = .BJ
        } else if upper == "NA" {
            option.areaCode = .NA
        } else if upper == "SG_B" {
            option.areaCode = .SG_B
        } else if upper == "SA" {
            option.areaCode = .SA
        } else if upper == "OMAN" {
            option.areaCode = .oman
        } else {
            option.areaCode = .SG
        }
    }

    func ko_startEightSecondTimeoutGuard() {
        let handler: (Timer) -> Void = { [weak self] fired in
            guard let self = self else { return }
            if fired == self.ko_timer {
                self.ko_timer = nil
            }
            self.ko_finish(nil)
        }
        let t = Timer(timeInterval: 8, repeats: false, block: handler)
        RunLoop.main.add(t, forMode: .common)
        ko_timer = t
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
            guard let self = self, !self.ko_pushConfigFinish else {
                self?.ko_finish(nil)
                return
            }
            let token: String? = (res.ko_code == 0) ? (res.ko_data as? String) : nil
            self.ko_connectWithToken(token)
        }
    }

    /// 校验Token有效性并发起融云连接
    func ko_connectWithToken(_ token: String?) {
        guard let token = token, !token.isEmpty else {
            ko_finish(nil)
            return
        }
        RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
            self?.ko_finish(token)
        }, error: { [weak self] _ in
            self?.ko_finish(nil)
        })
    }
}

// MARK: - Web Bridge Queue

private extension KoRemotePushMiddleware {

    func ko_drainPendingJavaScript() {
        let snapshot = ko_pendingJs
        ko_pendingJs = []
        var cursor = snapshot.startIndex
        while cursor < snapshot.endIndex {
            ko_evaluateJs?(snapshot[cursor])
            cursor = snapshot.index(after: cursor)
        }
    }

    func ko_drainPendingLocalPushes() {
        guard !ko_pendingLocalPush.isEmpty else { return }
        let batch = ko_pendingLocalPush
        ko_pendingLocalPush.removeAll()
        for item in batch {
            ko_onLocalPush?(item)
        }
    }

    func ko_isLocalPushNotification(_ userInfo: [AnyHashable: Any]) -> Bool {
        let payloadStr = userInfo["payload"] as? String
        let decoded = payloadStr?.data(using: .utf8)
        let payload = decoded.flatMap { KoJSONAdapter.ko_toDictFromData($0) }
        let flag = payload?["sfIsLocal"] as? String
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
        let escaped = ko_sanitizeJsonForJavaScript(json)
        ko_evaluateJavaScript("clickPush(\"" + escaped + "\");")
    }

    /// 对JSON字符串进行JavaScript安全转义处理
    func ko_sanitizeJsonForJavaScript(_ input: String) -> String {
        var result = input
        let pairs: [(String, String)] = [("\\", "\\\\"), ("\"", "\\\""), ("\n", "\\n"), ("\r", "")]
        for p in pairs {
            result = result.replacingOccurrences(of: p.0, with: p.1)
        }
        return result
    }
}

extension KoRemotePushMiddleware: KoRemotePushConnecting {}
