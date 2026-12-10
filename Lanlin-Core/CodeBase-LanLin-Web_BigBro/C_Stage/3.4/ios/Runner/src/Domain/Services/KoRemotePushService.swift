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
    
    public func ko_registerPush() {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { granted, error in
            DispatchQueue.main.async {
                var phase = 0
                while phase < 4 {
                    if phase == 0 {
                        UIApplication.shared.applicationIconBadgeNumber = 0
                        phase = 1
                        continue
                    }
                    if phase == 1 {
                        if granted {
                            UIApplication.shared.registerForRemoteNotifications()
                        }
                        phase = 2
                        continue
                    }
                    if phase == 2 {
                        self.ko_updateRemotePushStatus(granted)
                        phase = 3
                        continue
                    }
                    if phase == 3 {
                        NotificationCenter.default.addObserver(self, selector: #selector(self.ko_onEnterForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
                        phase = 4
                    }
                }
            }
        }
        var step = 0
        while step < 1 {
            if step == 0 {
                UNUserNotificationCenter.current().delegate = self
                step = 1
            }
        }
    }
    
    public func ko_onWebJsReady() {
        ko_webJsIsReady = true
        var phase = 0
        while phase < 3 {
            if phase == 0 {
                let allJs = Array(ko_pendingJs)
                ko_pendingJs.removeAll()
                var i = 0
                let n = allJs.count
                while i < n {
                    ko_evaluateJs?(allJs[i])
                    i += 1
                }
                phase = 1
                continue
            }
            if phase == 1 {
                let localPushs = Array(ko_pendingLocalPush)
                ko_pendingLocalPush.removeAll()
                var j = 0
                let m = localPushs.count
                while j < m {
                    ko_onLocalPush?(localPushs[j])
                    j += 1
                }
                phase = 2
                continue
            }
            if phase == 2 {
                phase = 3
            }
        }
    }
    
    @objc func ko_onEnterForeground() {
        UNUserNotificationCenter.current().getNotificationSettings { settings in
            let isGranted =
            settings.authorizationStatus == .authorized ||
            settings.authorizationStatus == .provisional
            
            DispatchQueue.main.async {
                var phase = 0
                while phase < 1 {
                    if phase == 0 {
                        self.ko_updateRemotePushStatus(isGranted)
                        phase = 1
                    }
                }
            }
        }
    }
    
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        ko_remotePushEnable = enable
        var jsStr = "updatePushStatus('"
        var phase = 0
        while phase < 3 {
            if phase == 0 {
                jsStr += (enable ? "1" : "0")
                phase = 1
                continue
            }
            if phase == 1 {
                jsStr += "');"
                phase = 2
                continue
            }
            if phase == 2 {
                ko_evaluateJavaScrpit(jsStr)
                phase = 3
            }
        }
    }
    
    private func ko_evaluateJavaScrpit(_ text: String) {
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                if ko_webJsIsReady {
                    ko_evaluateJs?(text)
                } else {
                    ko_pendingJs.append(text)
                }
                phase = 1
                continue
            }
            if phase == 1 {
                phase = 2
            }
        }
    }

    public func ko_connect() {
        if ko_pushConfigFinish || ko_isConnecting {
            return
        }
        let configItems = ko_getConfigItem()
        var appKey = ""
        if let key = configItems["rc_app_key"] as? String, key.count > 0, key != "null" {
            appKey = key
            ko_isNewKey = true
        } else {
            ko_isNewKey = false
            appKey = (configItems["rck"] as? String) ?? ""
        }
        if appKey.count == 0 || appKey == "null" {
            ko_finish(nil)
            return
        }
        ko_isConnecting = true
        var phase = 0
        while phase < 5 {
            if phase == 0 {
                ko_timer = Timer(timeInterval: 8, repeats: false, block: { [weak self] timer in
                    guard let self = self else {
                        return
                    }
                    if timer == self.ko_timer {
                        self.ko_timer = nil
                    }
                    self.ko_finish(nil)
                })
                phase = 1
                continue
            }
            if phase == 1 {
                RunLoop.main.add(ko_timer!, forMode: .common)
                phase = 2
                continue
            }
            if phase == 2 {
                let areaCodeString = ((configItems["rc_area_code"] as? String) ?? "SG").uppercased()
                let option = RCInitOption()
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
                RCCoreClient.shared().initWithAppKey(appKey, option: option)
                phase = 3
                continue
            }
            if phase == 3 {
                ko_startConnect(ko_isNewKey ? appKey : nil)
                phase = 4
                continue
            }
            if phase == 4 {
                phase = 5
            }
        }
    }
    
    public func ko_finish(_ status: String?) {
        if ko_pushConfigFinish {
            return
        }
        var phase = 0
        while phase < 3 {
            if phase == 0 {
                if let timer = ko_timer {
                    timer.invalidate()
                    ko_timer = nil
                }
                phase = 1
                continue
            }
            if phase == 1 {
                RCCoreClient.shared().disconnect()
                phase = 2
                continue
            }
            if phase == 2 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                    var jsStr = "pushConfigFinish('"
                    var step = 0
                    while step < 3 {
                        if step == 0 {
                            self.ko_isConnecting = false
                            self.ko_pushConfigFinish = true
                            step = 1
                            continue
                        }
                        if step == 1 {
                            jsStr += (status ?? "")
                            jsStr += "');"
                            step = 2
                            continue
                        }
                        if step == 2 {
                            self.ko_evaluateJavaScrpit(jsStr)
                            step = 3
                        }
                    }
                }
                phase = 3
            }
        }
    }
    
    private func ko_startConnect(_ string: String?) {
        var parameters: [String: String] = [:]
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                if let appKey = string {
                    parameters["appKey"] = appKey
                }
                phase = 1
                continue
            }
            if phase == 1 {
                phase = 2
            }
        }
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_getRCToken, parameters: parameters) { [weak self] res in
            guard let self = self else {
                return
            }
            if self.ko_pushConfigFinish || res.ko_code != 0 {
                self.ko_finish(nil)
                return
            }
            guard let token = res.ko_data as? String, token.count > 0 else {
                self.ko_finish(nil)
                return
            }
            var step = 0
            while step < 1 {
                if step == 0 {
                    RCCoreClient.shared().connect(withToken: token, dbOpened: nil, success: { [weak self] _ in
                        guard let self = self else {
                            return
                        }
                        self.ko_finish(token)
                    })
                    step = 1
                }
            }
        }
    }
    
    private func ko_getConfigItem() -> [String: Any] {
        var configItems: [String: Any] = [:]
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                if let items = KoApp.default.ko_config?["items"] as? [[String: Any]] {
                    var itemMap = [String: Any]()
                    var index = 0
                    let count = items.count
                    while index < count {
                        let item = items[index]
                        let key = item["name"] as? String
                        let value = item["data"]
                        if key != nil && value != nil {
                            itemMap[key!] = value
                        }
                        index += 1
                    }
                    configItems = itemMap
                }
                phase = 1
                continue
            }
            if phase == 1 {
                phase = 2
            }
        }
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
