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
    private var ko_pendingJs: Array<String> = Array<String>()
    private var ko_webJsIsReady = false
    private var ko_pendingLocalPush: Array<Dictionary<String, Any>> = Array<Dictionary<String, Any>>()
    
    public func ko_registerPush() {
        let opts = ko_pushAuthorizationOptions()
        UNUserNotificationCenter.current().requestAuthorization(options: opts) { [weak self] granted, error in
            guard let self = self else { return }
            DispatchQueue.main.async {
                UIApplication.shared.applicationIconBadgeNumber = 0
                if granted {
                    UIApplication.shared.registerForRemoteNotifications()
                }
                self.ko_updateRemotePushStatus(granted)
                NotificationCenter.default.addObserver(self, selector: #selector(self.ko_onEnterForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
            }
        }
        UNUserNotificationCenter.current().delegate = self
    }
    
    public func ko_onWebJsReady() {
        ko_webJsIsReady = true
        let allJs = ko_copyPendingJs()
        ko_pendingJs.removeAll()
        var idx = 0
        while idx < allJs.count {
            ko_evaluateJs?(allJs[idx])
            idx = idx + 1
        }
        let localPushs = ko_copyPendingLocalPush()
        ko_pendingLocalPush.removeAll()
        var j = 0
        while j < localPushs.count {
            ko_onLocalPush?(localPushs[j])
            j = j + 1
        }
    }
    
    private func ko_copyPendingJs() -> Array<String> {
        var out = Array<String>()
        var i = 0
        while i < ko_pendingJs.count {
            out.append(ko_pendingJs[i])
            i = i + 1
        }
        return out
    }
    
    private func ko_copyPendingLocalPush() -> Array<Dictionary<String, Any>> {
        var out = Array<Dictionary<String, Any>>()
        var i = 0
        while i < ko_pendingLocalPush.count {
            out.append(ko_pendingLocalPush[i])
            i = i + 1
        }
        return out
    }
    
    private func ko_pushAuthorizationOptions() -> UNAuthorizationOptions {
        var opts = UNAuthorizationOptions()
        opts.insert(.alert)
        opts.insert(.sound)
        return opts
    }
    
    @objc func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            guard let self = self else { return }
            let isGranted =
            settings.authorizationStatus == .authorized ||
            settings.authorizationStatus == .provisional
            
            DispatchQueue.main.async {
                self.ko_updateRemotePushStatus(isGranted)
            }
        }
    }
    
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        var step = 0
        var jsStr = ""
        if step == 0 {
            jsStr = "updatePushStatus('"
            jsStr += (enable ? "1" : "0")
            jsStr += "');"
            step = 1
        }
        if step == 1 {
            ko_evaluateJavaScrpit(jsStr)
        }
    }
    
    private func ko_evaluateJavaScrpit(_ text: String) {
        var step = 0
        if step == 0 {
            if ko_webJsIsReady {
                ko_evaluateJs?(text)
                return
            }
            step = 1
        }
        if step == 1 {
            ko_pendingJs.append(text)
        }
    }

    public func ko_connect() {
        if ko_pushConfigFinish || ko_isConnecting {
            return
        }
        let configItems = ko_getConfigItem()
        let resolved = ko_resolveAppKeyFromConfig(configItems: configItems)
        let appKey = resolved.0
        if appKey.count == 0 || appKey == "null" {
            ko_finish(nil)
            return
        }
        ko_isNewKey = resolved.1
        ko_isConnecting = true
        ko_timer = Timer(timeInterval: 8, repeats: false, block: { [weak self] timer in
            guard let self = self else {
                return
            }
            if timer == self.ko_timer {
                self.ko_timer = nil
            }
            self.ko_finish(nil)
        })
        RunLoop.main.add(ko_timer!, forMode: .common)
        let areaCodeString = ((configItems["rc_area_code"] as? String) ?? "SG").uppercased()
        let option = RCInitOption()
        ko_applyAreaCodeToOption(option: option, areaCodeString: areaCodeString)
        RCCoreClient.shared().initWithAppKey(appKey, option: option)
        ko_startConnect(ko_isNewKey ? appKey : nil)
    }
    
    /// 从 config 解析 appKey 与是否为新 key，(appKey, isNewKey)
    private func ko_resolveAppKeyFromConfig(configItems: [String: Any]) -> (String, Bool) {
        let rcKey = configItems["rc_app_key"] as? String
        if rcKey != nil && (rcKey?.count ?? 0) > 0 && rcKey != "null" {
            return (rcKey!, true)
        }
        let fallback = (configItems["rck"] as? String) ?? ""
        return (fallback, false)
    }
    
    private func ko_applyAreaCodeToOption(option: RCInitOption, areaCodeString: String) {
        if areaCodeString == "BJ" {
            option.areaCode = .BJ
        } else if areaCodeString == "NA" {
            option.areaCode = .NA
        } else if areaCodeString == "SG_B" {
            option.areaCode = .SG_B
        } else if areaCodeString == "SA" {
            option.areaCode = .SA
        } else if areaCodeString == "OMAN" {
            option.areaCode = .oman
        } else {
            option.areaCode = .SG
        }
    }
    
    public func ko_finish(_ status: String?) {
        if ko_pushConfigFinish {
            return
        }
        if let timer = ko_timer {
            timer.invalidate()
            ko_timer = nil
        }
        RCCoreClient.shared().disconnect()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            guard let self = self else { return }
            self.ko_isConnecting = false
            self.ko_pushConfigFinish = true
            var jsStr = "pushConfigFinish('"
            jsStr += (status ?? "")
            jsStr += "');"
            self.ko_evaluateJavaScrpit(jsStr)
        }
    }
    
    private func ko_startConnect(_ string: String?) {
        let parameters = ko_connectRequestParameters(appKey: string)
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self else {
                return
            }
            guard !self.ko_pushConfigFinish, res.ko_code == 0, let token = res.ko_data as? String, token.count > 0 else {
                self.ko_finish(nil)
                return
            }
            RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
                guard let self = self else {
                    return
                }
                self.ko_finish(token)
            })
        }
    }
    
    private func ko_connectRequestParameters(appKey: String?) -> [String: Any] {
        var parameters = Dictionary<String, Any>()
        if let key = appKey, key.count > 0 {
            parameters["appKey"] = key
        }
        return parameters
    }
    
    private func ko_getConfigItem() -> [String: Any] {
        let configItems = ko_buildConfigItemMap()
        return configItems
    }
    
    private func ko_buildConfigItemMap() -> [String: Any] {
        var configItems = Dictionary<String, Any>()
        guard let items = KoApp.default.ko_config?["items"] as? Array<Dictionary<String, Any>> else {
            return configItems
        }
        var itemMap = Dictionary<String, Any>()
        var idx = 0
        while idx < items.count {
            let item = items[idx]
            let key = item["name"] as? String
            let value = item["data"]
            if key != nil && value != nil {
                itemMap[key!] = value
            }
            idx = idx + 1
        }
        configItems = itemMap
        return configItems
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
            let writeOpts = JSONSerialization.WritingOptions()
            if JSONSerialization.isValidJSONObject(userInfo),
               let data = try? JSONSerialization.data(withJSONObject: userInfo, options: writeOpts),
               let json = String(data: data, encoding: .utf8) {
                
                let escapedJson = json
                    .replacingOccurrences(of: "\\", with: "\\\\")
                    .replacingOccurrences(of: "\"", with: "\\\"")
                    .replacingOccurrences(of: "\n", with: "\\n")
                    .replacingOccurrences(of: "\r", with: "")
                
                let jsStr = "clickPush(" +
                    "\"" +
                    escapedJson +
                    "\"" +
                    ");"
                self.ko_evaluateJavaScrpit(jsStr)
            }
        }
        
        completionHandler()
    }
}
