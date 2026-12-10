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
                self?.ko_handleAuthorizationResult(granted)
            }
        }
        UNUserNotificationCenter.current().delegate = self
    }

    // MARK: - Web JS Ready

    func ko_onWebJsReady() {
        ko_webJsIsReady = true
        if !ko_pendingJs.isEmpty {
            ko_drainPendingJavaScript()
        }
        if !ko_pendingLocalPush.isEmpty {
            ko_drainPendingLocalPushes()
        }
    }

    // MARK: - Foreground Observer

    @objc private func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            let statusCheckers: [() -> Bool] = [
                { settings.authorizationStatus == .authorized },
                { settings.authorizationStatus == .provisional }
            ]
            let granted = statusCheckers.contains { $0() }
            DispatchQueue.main.async {
                self?.ko_updateRemotePushStatus(granted)
            }
        }
    }

    // MARK: - Push Status

    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        let statusPayload = ko_buildPushStatusScript(enable)
        ko_evaluateJavaScript(statusPayload)
    }

    private func ko_evaluateJavaScript(_ text: String) {
        let destinations: [(condition: Bool, action: () -> Void)] = [
            (ko_webJsIsReady, { [weak self] in self?.ko_evaluateJs?(text) }),
            (!ko_webJsIsReady, { [weak self] in self?.ko_pendingJs.append(text) })
        ]
        destinations.first { $0.condition }?.action()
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
        ko_initRongCloudSDK(items: items, appKey: resolved.appKey)
        ko_fetchRcTokenAndConnect(appKeyParameter: ko_isNewKey ? resolved.appKey : nil)
    }

    func ko_finish(_ status: String?) {
        guard !ko_pushConfigFinish else {
            return
        }
        ko_cancelTimeoutGuard()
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

// MARK: - Registration Helpers

private extension KoRemotePushMiddleware {

    /// 处理通知授权回调结果
    func ko_handleAuthorizationResult(_ granted: Bool) {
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

    /// 构建推送状态 JS 指令字符串
    func ko_buildPushStatusScript(_ enable: Bool) -> String {
        let flag = enable ? "1" : "0"
        return "updatePushStatus('" + flag + "');"
    }
}

// MARK: - RongCloud Helpers

private extension KoRemotePushMiddleware {

    func ko_resolveRongCloudAppKey(from items: [String: Any]) -> (appKey: String, usesRcAppKeyField: Bool)? {
        let candidates: [(key: String, isNew: Bool)] = [("rc_app_key", true), ("rck", false)]
        for candidate in candidates {
            let value = (items[candidate.key] as? String) ?? ""
            if !value.isEmpty, value != "null" {
                return (value, candidate.isNew)
            }
        }
        return nil
    }

    func ko_configItemsMap() -> [String: Any] {
        guard let items = KoApp.default.ko_config?["items"] as? [[String: Any]] else {
            return [:]
        }
        return items.reduce(into: [String: Any]()) { result, item in
            if let name = item["name"] as? String, let data = item["data"] {
                result[name] = data
            }
        }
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
        let t = ko_makeTimeoutTimer()
        ko_timer = t
        RunLoop.main.add(t, forMode: .common)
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
            self?.ko_handleTokenResponse(res)
        }
    }

    /// 初始化融云 SDK 并设置区域
    func ko_initRongCloudSDK(items: [String: Any], appKey: String) {
        let option = RCInitOption()
        let areaRaw = (items["rc_area_code"] as? String) ?? "SG"
        ko_applyRongCloudAreaCode(areaRaw, to: option)
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
    }

    /// 取消并清理超时计时器
    func ko_cancelTimeoutGuard() {
        ko_timer?.invalidate()
        ko_timer = nil
    }

    /// 构造超时 Timer，8 秒后触发 finish
    func ko_makeTimeoutTimer() -> Timer {
        return Timer(timeInterval: 8, repeats: false, block: { [weak self] timer in
            guard let self = self else { return }
            if timer == self.ko_timer {
                self.ko_timer = nil
            }
            self.ko_finish(nil)
        })
    }

    /// 处理 Token 请求响应并驱动 SDK 连接
    func ko_handleTokenResponse(_ res: KoResponseModel) {
        guard !ko_pushConfigFinish,
              res.ko_code == 0,
              let token = res.ko_data as? String,
              !token.isEmpty else {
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
        _ = snapshot.reduce(0) { count, js -> Int in
            ko_evaluateJs?(js)
            return count + 1
        }
    }

    func ko_drainPendingLocalPushes() {
        var index = 0
        let snapshot = ko_pendingLocalPush
        ko_pendingLocalPush = []
        while index < snapshot.count {
            ko_onLocalPush?(snapshot[index])
            index += 1
        }
    }

    func ko_isLocalPushNotification(_ userInfo: [AnyHashable: Any]) -> Bool {
        guard let sfIsLocal = ko_extractLocalPushFlag(from: userInfo) else {
            return false
        }
        return sfIsLocal == "1"
    }

    func ko_deliverOrQueueLocalPush(_ userInfo: [String: Any]) {
        let dispatcher: [Bool: () -> Void] = [
            true: { [weak self] in self?.ko_onLocalPush?(userInfo) },
            false: { [weak self] in self?.ko_pendingLocalPush.append(userInfo) }
        ]
        dispatcher[ko_webJsIsReady]?()
    }

    func ko_deliverRemotePushClickAsJavaScript(_ userInfo: [AnyHashable: Any]) {
        guard let data = KoJSONAdapter.ko_toData(userInfo),
              let json = String(data: data, encoding: .utf8) else {
            return
        }
        let replacements: [(target: String, replacement: String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\""),
            ("\n", "\\n"),
            ("\r", "")
        ]
        let escaped = replacements.reduce(json) { current, pair in
            current.replacingOccurrences(of: pair.target, with: pair.replacement)
        }
        ko_evaluateJavaScript("clickPush(\"" + escaped + "\");")
    }

    /// 从 userInfo 中解析本地推送标识字段
    func ko_extractLocalPushFlag(from userInfo: [AnyHashable: Any]) -> String? {
        guard let payloadStr = userInfo["payload"] as? String,
              let data = payloadStr.data(using: .utf8),
              let payload = KoJSONAdapter.ko_toDictFromData(data) else {
            return nil
        }
        return payload["sfIsLocal"] as? String
    }
}

extension KoRemotePushMiddleware: KoRemotePushConnecting {}
