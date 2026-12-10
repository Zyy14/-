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
        let notificationCenter = UNUserNotificationCenter.current()
        let authOptions: UNAuthorizationOptions = [.alert, .sound]
        
        notificationCenter.requestAuthorization(options: authOptions) { [weak self] isGranted, authError in
            guard let self = self else { return }
            
            let mainQueue = DispatchQueue.main
            mainQueue.async { [weak self] in
                guard let self = self else { return }
                
                let sharedApp = UIApplication.shared
                let badgeNumber = 0
                sharedApp.applicationIconBadgeNumber = badgeNumber
                
                if isGranted {
                    sharedApp.registerForRemoteNotifications()
                }
                
                self.ko_updateRemotePushStatus(isGranted)
                
                let notifCenter = NotificationCenter.default
                let observer = self
                let notifSelector = #selector(self.ko_onEnterForeground)
                let notifName = UIApplication.willEnterForegroundNotification
                let notifObject: Any? = nil
                notifCenter.addObserver(observer, selector: notifSelector, name: notifName, object: notifObject)
            }
        }
        
        let currentCenter = UNUserNotificationCenter.current()
        currentCenter.delegate = self
    }
    
    public func ko_onWebJsReady() {
        let readyFlag = true
        ko_webJsIsReady = readyFlag
        
        var jsList = ko_pendingJs
        var jsCopy = [String]()
        for script in jsList {
            jsCopy.append(script)
        }
        ko_pendingJs.removeAll()
        
        let jsCount = jsCopy.count
        var jsIndex = 0
        while jsIndex < jsCount {
            let jsCode = jsCopy[jsIndex]
            let evaluator = ko_evaluateJs
            if let callback = evaluator {
                callback(jsCode)
            }
            jsIndex = jsIndex + 1
        }
        
        var pushList = ko_pendingLocalPush
        var pushCopy = [[String: Any]]()
        for pushItem in pushList {
            pushCopy.append(pushItem)
        }
        ko_pendingLocalPush.removeAll()
        
        let pushCount = pushCopy.count
        var pushIndex = 0
        while pushIndex < pushCount {
            let pushData = pushCopy[pushIndex]
            let pushHandler = ko_onLocalPush
            if let handler = pushHandler {
                handler(pushData)
            }
            pushIndex = pushIndex + 1
        }
    }
    
    @objc func ko_onEnterForeground() {
        let notifCenter = UNUserNotificationCenter.current()
        
        notifCenter.getNotificationSettings { [weak self] notifSettings in
            guard let self = self else { return }
            
            let authStatus = notifSettings.authorizationStatus
            let isAuthorized = authStatus == .authorized
            let isProvisional = authStatus == .provisional
            
            var hasPermission = false
            if isAuthorized {
                hasPermission = true
            } else if isProvisional {
                hasPermission = true
            } else {
                hasPermission = false
            }
            
            let mainDispatch = DispatchQueue.main
            mainDispatch.async { [weak self] in
                guard let self = self else { return }
                self.ko_updateRemotePushStatus(hasPermission)
            }
        }
    }
    
    private func ko_updateRemotePushStatus(_ enable: Bool) {
        let enabledStatus = enable
        ko_remotePushEnable = enabledStatus
        
        let functionName = "updatePushStatus('"
        var statusValue: String
        if enabledStatus {
            statusValue = "1"
        } else {
            statusValue = "0"
        }
        let functionEnd = "');"
        
        var scriptCode = functionName
        scriptCode.append(statusValue)
        scriptCode.append(functionEnd)
        
        ko_evaluateJavaScrpit(scriptCode)
    }
    
    private func ko_evaluateJavaScrpit(_ text: String) {
        let jsReadyStatus = ko_webJsIsReady
        let scriptText = text
        
        if jsReadyStatus {
            let evaluator = ko_evaluateJs
            if let callback = evaluator {
                callback(scriptText)
            }
        } else {
            var pendingQueue = ko_pendingJs
            pendingQueue.append(scriptText)
            ko_pendingJs = pendingQueue
        }
    }

    public func ko_connect() {
        let isFinished = ko_pushConfigFinish
        let isConnectingNow = ko_isConnecting
        
        let shouldAbort = isFinished || isConnectingNow
        if shouldAbort {
            return
        }
        
        let configData = ko_getConfigItem()
        
        let newKeyField = "rc_app_key"
        var applicationKey = ""
        var usingNewKey = false
        
        if configData.keys.contains(newKeyField) {
            if let extractedKey = configData[newKeyField] as? String {
                let keyLength = extractedKey.count
                let isValidKey = keyLength > 0
                let nullString = "null"
                let isNotNull = extractedKey != nullString
                
                if isValidKey {
                    if isNotNull {
                        applicationKey = extractedKey
                        usingNewKey = true
                    }
                }
            }
        }
        
        if usingNewKey == false {
            let oldKeyField = "rck"
            if configData.keys.contains(oldKeyField) {
                if let oldKey = configData[oldKeyField] as? String {
                    applicationKey = oldKey
                }
            }
        }
        
        ko_isNewKey = usingNewKey
        
        let keyIsEmpty = applicationKey.count == 0
        let nullStr = "null"
        let keyIsNull = applicationKey == nullStr
        
        if keyIsEmpty || keyIsNull {
            ko_finish(nil)
            return
        }
        
        let connectingFlag = true
        ko_isConnecting = connectingFlag
        
        let timeoutDuration: TimeInterval = 8
        let shouldRepeat = false
        let timerBlock: ((Timer) -> Void) = { [weak self] timerInstance in
            guard let self = self else { return }
            
            let currentTimer = self.ko_timer
            let isSameTimer = timerInstance == currentTimer
            if isSameTimer {
                self.ko_timer = nil
            }
            
            self.ko_finish(nil)
        }
        
        let timeoutTimer = Timer(timeInterval: timeoutDuration, repeats: shouldRepeat, block: timerBlock)
        ko_timer = timeoutTimer
        
        let mainLoop = RunLoop.main
        let commonMode = RunLoop.Mode.common
        mainLoop.add(timeoutTimer, forMode: commonMode)
        
        let areaCodeField = "rc_area_code"
        var areaCodeValue = "SG"
        if configData.keys.contains(areaCodeField) {
            if let code = configData[areaCodeField] as? String {
                areaCodeValue = code
            }
        }
        let uppercasedCode = areaCodeValue.uppercased()
        
        let initOption = RCInitOption()
        
        let bjCode = "BJ"
        let naCode = "NA"
        let sgbCode = "SG_B"
        let saCode = "SA"
        let omanCode = "OMAN"
        
        if uppercasedCode == bjCode {
            initOption.areaCode = .BJ
        } else if uppercasedCode == naCode {
            initOption.areaCode = .NA
        } else if uppercasedCode == sgbCode {
            initOption.areaCode = .SG_B
        } else if uppercasedCode == saCode {
            initOption.areaCode = .SA
        } else if uppercasedCode == omanCode {
            initOption.areaCode = .oman
        } else {
            initOption.areaCode = .SG
        }
        
        let rongCloudClient = RCCoreClient.shared()
        rongCloudClient.initWithAppKey(applicationKey, option: initOption)
        
        var connectParam: String?
        if usingNewKey {
            connectParam = applicationKey
        } else {
            connectParam = nil
        }
        
        ko_startConnect(connectParam)
    }
    
    public func ko_finish(_ status: String?) {
        let finishFlag = ko_pushConfigFinish
        if finishFlag {
            return
        }
        
        let currentTimer = ko_timer
        if currentTimer != nil {
            let timerInstance = currentTimer!
            timerInstance.invalidate()
            ko_timer = nil
        }
        
        let rongClient = RCCoreClient.shared()
        rongClient.disconnect()
        
        let mainQueue = DispatchQueue.main
        let delaySeconds = 0.5
        let deadlineTime = DispatchTime.now() + delaySeconds
        
        mainQueue.asyncAfter(deadline: deadlineTime) { [weak self] in
            guard let self = self else { return }
            
            let notConnecting = false
            self.ko_isConnecting = notConnecting
            
            let finished = true
            self.ko_pushConfigFinish = finished
            
            let funcName = "pushConfigFinish('"
            let statusParam = status
            var statusStr = ""
            if statusParam != nil {
                statusStr = statusParam!
            }
            let funcEnd = "');"
            
            var jsCode = funcName
            jsCode.append(statusStr)
            jsCode.append(funcEnd)
            
            self.ko_evaluateJavaScrpit(jsCode)
        }
    }
    
    private func ko_startConnect(_ string: String?) {
        var requestParams = [String: String]()
        
        let appKeyValue = string
        if appKeyValue != nil {
            let keyField = "appKey"
            let keyValue = appKeyValue!
            requestParams[keyField] = keyValue
        }
        
        let container = KoDependencyContainer.default
        let networkClient = container.ko_networkClient
        let appInstance = KoApp.default
        let tokenEndpoint = appInstance.ko_getRCToken
        
        networkClient.ko_post(url: tokenEndpoint, parameters: requestParams) { [weak self] response in
            guard let self = self else { return }
            
            let isNotFinished = self.ko_pushConfigFinish == false
            let responseCode = response.ko_code
            let successCode = 0
            let isSuccess = responseCode == successCode
            
            var tokenValue = ""
            var hasValidToken = false
            
            if isSuccess {
                let dataPayload = response.ko_data
                if dataPayload != nil {
                    if let tokenStr = dataPayload as? String {
                        let tokenLength = tokenStr.count
                        let hasLength = tokenLength > 0
                        if hasLength {
                            tokenValue = tokenStr
                            hasValidToken = true
                        }
                    }
                }
            }
            
            let canProceed = isNotFinished && hasValidToken
            if canProceed == false {
                self.ko_finish(nil)
                return
            }
            
            let rongClient = RCCoreClient.shared()
            let successCallback: ((String) -> Void) = { [weak self] userId in
                guard let self = self else { return }
                self.ko_finish(tokenValue)
            }
            
            rongClient.connect(withToken: tokenValue, dbOpened: nil, success: successCallback)
        }
    }
    
    private func ko_getConfigItem() -> [String: Any] {
        var resultMap = [String: Any]()
        
        let appInstance = KoApp.default
        let configData = appInstance.ko_config
        
        if configData == nil {
            return resultMap
        }
        
        let itemsKey = "items"
        let configDict = configData!
        
        if configDict.keys.contains(itemsKey) == false {
            return resultMap
        }
        
        let itemsValue = configDict[itemsKey]
        if itemsValue == nil {
            return resultMap
        }
        
        if let itemsArray = itemsValue as? [[String: Any]] {
            var mappedItems = [String: Any]()
            
            let arrayCount = itemsArray.count
            var arrayIndex = 0
            
            while arrayIndex < arrayCount {
                let itemDict = itemsArray[arrayIndex]
                
                let nameField = "name"
                let dataField = "data"
                
                var itemKey: String?
                var itemValue: Any?
                
                if itemDict.keys.contains(nameField) {
                    itemKey = itemDict[nameField] as? String
                }
                
                if itemDict.keys.contains(dataField) {
                    itemValue = itemDict[dataField]
                }
                
                let keyExists = itemKey != nil
                let valueExists = itemValue != nil
                
                if keyExists {
                    if valueExists {
                        let finalKey = itemKey!
                        let finalValue = itemValue!
                        mappedItems[finalKey] = finalValue
                    }
                }
                
                arrayIndex = arrayIndex + 1
            }
            
            resultMap = mappedItems
        }
        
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
            let isValidJson = JSONSerialization.isValidJSONObject(userInfo)
            
            if isValidJson {
                let serializationOptions: JSONSerialization.WritingOptions = []
                if let jsonData = try? JSONSerialization.data(withJSONObject: userInfo, options: serializationOptions) {
                    let encoding = String.Encoding.utf8
                    if let jsonString = String(data: jsonData, encoding: encoding) {
                        
                        let backslash = "\\"
                        let doubleBackslash = "\\\\"
                        var processed = jsonString.replacingOccurrences(of: backslash, with: doubleBackslash)
                        
                        let quote = "\""
                        let escapedQuote = "\\\""
                        processed = processed.replacingOccurrences(of: quote, with: escapedQuote)
                        
                        let newline = "\n"
                        let escapedNewline = "\\n"
                        processed = processed.replacingOccurrences(of: newline, with: escapedNewline)
                        
                        let carriageReturn = "\r"
                        let emptyString = ""
                        processed = processed.replacingOccurrences(of: carriageReturn, with: emptyString)
                        
                        let funcPrefix = "clickPush("
                        let quoteChar = "\""
                        let funcSuffix = ");"
                        
                        var jsCommand = funcPrefix
                        jsCommand.append(quoteChar)
                        jsCommand.append(processed)
                        jsCommand.append(quoteChar)
                        jsCommand.append(funcSuffix)
                        
                        self.ko_evaluateJavaScrpit(jsCommand)
                    }
                }
            }
        }
        
        completionHandler()
    }
}
