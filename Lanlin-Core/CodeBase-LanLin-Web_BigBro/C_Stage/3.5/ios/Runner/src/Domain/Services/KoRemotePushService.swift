//
//  KoRemotePushService.swift
//  Runner
//
//  Created by apple on 2026/1/26.
//

import Foundation
import RongIMLibCore
import UserNotifications

class KoRemotePushService: NSObject, UNUserNotificationCenterDelegate {
    static let ko_shared = KoRemotePushService()
    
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
    
    // 区域代码映射表
    private var ko_areaCodeMapping: [String: RCAreaCode] {
        return [
            "BJ": .BJ,
            "NA": .NA,
            "SG_B": .SG_B,
            "SA": .SA,
            "OMAN": .oman
        ]
    }
    
    public func ko_registerPush() {
        
        let center = UNUserNotificationCenter.current()
        let authOptions: UNAuthorizationOptions = [.alert, .sound]
        center.requestAuthorization(options: authOptions) { [weak self] granted, _ in
            let resultHandler: () -> Void = {
                guard let strongSelf = self else {
                    return
                }
                UIApplication.shared.applicationIconBadgeNumber = 0
                let needRegister = granted
                if needRegister {
                    UIApplication.shared.registerForRemoteNotifications()
                }
                strongSelf.ko_updateRemotePushStatus(granted)
                NotificationCenter.default.addObserver(
                    strongSelf,
                    selector: #selector(strongSelf.ko_onEnterForeground),
                    name: UIApplication.willEnterForegroundNotification,
                    object: nil
                )
            }
            DispatchQueue.main.async(execute: resultHandler)
        }
        center.delegate = self
    }
    
    public func ko_onWebJsReady() {
        
        ko_webJsIsReady = true
        ko_flushPendingQueues { [weak self] jsScript, localInfo in
            if let script = jsScript {
                self?.ko_evaluateJs?(script)
            }
            if let info = localInfo {
                self?.ko_onLocalPush?(info)
            }
        }
    }
    
    // 刷新待处理队列
    private func ko_flushPendingQueues(_ handler: (String?, [String: Any]?) -> Void) {
        let jsSnapshot = ko_pendingJs
        ko_pendingJs = []
        jsSnapshot.forEach { handler($0, nil) }
        let pushSnapshot = ko_pendingLocalPush
        ko_pendingLocalPush = []
        pushSnapshot.forEach { handler(nil, $0) }
    }
    
    @objc func ko_onEnterForeground() {
        
        let settingsHandler: (UNNotificationSettings) -> Void = { [weak self] settings in
            let statusCheck = settings.authorizationStatus
            var isGranted = false
            if statusCheck == .authorized {
                isGranted = true
            } else if statusCheck == .provisional {
                isGranted = true
            }
            DispatchQueue.main.async {
                self?.ko_updateRemotePushStatus(isGranted)
            }
        }
        UNUserNotificationCenter.current().getNotificationSettings(completionHandler: settingsHandler)
    }
    
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        
        ko_remotePushEnable = enable
        let statusCode: String
        if enable {
            statusCode = "1"
        } else {
            statusCode = "0"
        }
        let jsCommand = ko_buildJsInvocation("updatePushStatus", statusCode)
        ko_evaluateJavaScrpit(jsCommand)
    }
    
    // 构建JS调用字符串
    private func ko_buildJsInvocation(_ funcName: String, _ param: String) -> String {
        var result = funcName
        result = result + "('"
        result = result + param
        result = result + "');"
        return result
    }
    
    private func ko_evaluateJavaScrpit(_ text: String) {
        
        guard ko_webJsIsReady else {
            ko_pendingJs.append(text)
            return
        }
        ko_evaluateJs?(text)
    }

    public func ko_connect() {
        
        let canProceed = !ko_pushConfigFinish && !ko_isConnecting
        guard canProceed else {
            return
        }
        let configItems = ko_getConfigItem()
        let resolvedKey = ko_resolveAppKey(configItems)
        guard let appKey = resolvedKey else {
            ko_finish(nil)
            return
        }
        ko_isConnecting = true
        ko_scheduleConnectionTimeout()
        let areaCodeRaw = (configItems["rc_area_code"] as? String) ?? "SG"
        let areaCodeUpper = areaCodeRaw.uppercased()
        let option = RCInitOption()
        option.areaCode = ko_areaCodeMapping[areaCodeUpper] ?? .SG
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
        var tokenParam: String?
        if ko_isNewKey {
            tokenParam = appKey
        }
        ko_startConnect(tokenParam)
    }
    
    // 解析AppKey配置
    private func ko_resolveAppKey(_ config: [String: Any]) -> String? {
        let newKeyCandidate = config["rc_app_key"] as? String
        let newKeyValid = newKeyCandidate != nil && newKeyCandidate!.count > 0 && newKeyCandidate != "null"
        if newKeyValid {
            ko_isNewKey = true
            return newKeyCandidate
        }
        ko_isNewKey = false
        let legacyKey = (config["rck"] as? String) ?? ""
        let legacyValid = legacyKey.count > 0 && legacyKey != "null"
        if legacyValid {
            return legacyKey
        }
        return nil
    }
    
    // 设置连接超时定时器
    private func ko_scheduleConnectionTimeout() {
        let timeoutInterval: TimeInterval = 8
        let timerBlock: (Timer) -> Void = { [weak self] timer in
            guard let strongSelf = self else {
                return
            }
            let isCurrentTimer = timer == strongSelf.ko_timer
            if isCurrentTimer {
                strongSelf.ko_timer = nil
            }
            strongSelf.ko_finish(nil)
        }
        ko_timer = Timer(timeInterval: timeoutInterval, repeats: false, block: timerBlock)
        RunLoop.main.add(ko_timer!, forMode: .common)
    }
    
    public func ko_finish(_ status: String?) {
        
        guard !ko_pushConfigFinish else {
            return
        }
        ko_timer?.invalidate()
        ko_timer = nil
        RCCoreClient.shared().disconnect()
        let delayTime: TimeInterval = 0.5
        let finishBlock: () -> Void = { [weak self] in
            guard let strongSelf = self else {
                return
            }
            strongSelf.ko_isConnecting = false
            strongSelf.ko_pushConfigFinish = true
            let statusParam = status ?? ""
            let jsCommand = strongSelf.ko_buildJsInvocation("pushConfigFinish", statusParam)
            strongSelf.ko_evaluateJavaScrpit(jsCommand)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + delayTime, execute: finishBlock)
    }
    
    private func ko_startConnect(_ string: String?) {
        
        var parameters: [String: String] = [:]
        if let appKey = string {
            parameters["appKey"] = appKey
        }
        let networkClient = KoDependencyContainer.default.ko_networkClient
        let tokenUrl = KoApp.default.ko_getRCToken
        let responseHandler: (KoNetworkResponse) -> Void = { [weak self] res in
            self?.ko_handleTokenResponse(res)
        }
        networkClient.ko_post(url: tokenUrl, parameters: parameters, completion: responseHandler)
    }
    
    // 处理Token响应
    private func ko_handleTokenResponse(_ res: KoNetworkResponse) {
        let configFinished = ko_pushConfigFinish
        let codeValid = res.ko_code == 0
        let tokenData = res.ko_data as? String
        let tokenValid = tokenData != nil && tokenData!.count > 0
        let allConditionsMet = !configFinished && codeValid && tokenValid
        guard allConditionsMet else {
            ko_finish(nil)
            return
        }
        let token = tokenData!
        let successHandler: (String?) -> Void = { [weak self] _ in
            self?.ko_finish(token)
        }
        RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: successHandler)
    }
    
    private func ko_getConfigItem() -> [String: Any] {
        
        guard let itemsArray = KoApp.default.ko_config?["items"] as? [[String: Any]] else {
            return [:]
        }
        var resultMap: [String: Any] = [:]
        let transformBlock: ([String: Any]) -> Void = { item in
            guard let itemName = item["name"] as? String else {
                return
            }
            guard let itemData = item["data"] else {
                return
            }
            resultMap[itemName] = itemData
        }
        itemsArray.forEach(transformBlock)
        return resultMap
    }
    
    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse, withCompletionHandler completionHandler: @escaping () -> Void) {
        
        let userInfo = response.notification.request.content.userInfo
        
        var isLocalPush = false

        if let payloadStr = userInfo["payload"] as? String,
           let data = payloadStr.data(using: .utf8),
           let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let sfIsLocal = payload["sfIsLocal"] as? String {

            isLocalPush = sfIsLocal == "1"
        }
        
        if isLocalPush {
            if let userInfo = userInfo as? [String: Any] {
                if ko_webJsIsReady {
                    ko_onLocalPush?(userInfo)
                } else {
                    ko_pendingLocalPush.append(userInfo)
                }
            }
        } else {
            if JSONSerialization.isValidJSONObject(userInfo),
               let data = try? JSONSerialization.data(withJSONObject: userInfo, options: []),
               let json = String(data: data, encoding: .utf8) {
                
                let escapedJson = json
                    .replacingOccurrences(of: "\\", with: "\\\\")
                    .replacingOccurrences(of: "\"", with: "\\\"")
                    .replacingOccurrences(of: "\n", with: "\\n")
                    .replacingOccurrences(of: "\r", with: "")
                
                let jsStr = "clickPush(" +
                "\"" +
                "\(escapedJson)" +
                "\"" +
                ");"
                self.ko_evaluateJavaScrpit(jsStr)
            }
        }
        
        completionHandler()
    }
}
