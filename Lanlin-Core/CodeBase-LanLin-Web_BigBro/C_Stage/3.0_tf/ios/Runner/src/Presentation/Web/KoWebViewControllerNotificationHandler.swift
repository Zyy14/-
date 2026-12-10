//
//  KoWebViewControllerNotificationHandler.swift
//  Swift-Web
//
//  Created by Refactor on 2026/01/16.
//

import UIKit
import UserNotifications

/// WebViewController通知处理辅助类
class KoWebViewControllerNotificationHandler: NSObject {
    weak var viewController: KoWebViewController?
    
    init(viewController: KoWebViewController) {
        self.viewController = viewController
        super.init()
    }
    
    /// 设置系统通知监听
    func ko_setupNotifications() {
        var observerConfigs: [(Selector, Notification.Name)] = []
        observerConfigs.append((#selector(ko_notifyScreenshotTaken), UIApplication.userDidTakeScreenshotNotification))
        observerConfigs.append((#selector(ko_notifyScreenRecordingChanged), UIScreen.capturedDidChangeNotification))
        observerConfigs.append((#selector(ko_handleAppBecomeActive), UIApplication.didBecomeActiveNotification))
        observerConfigs.append((#selector(ko_handleAppEnterBackground), UIApplication.didEnterBackgroundNotification))
        observerConfigs.append((#selector(ko_handleKeyboardNotification(_:)), UIResponder.keyboardWillChangeFrameNotification))
        observerConfigs.append((#selector(ko_onBindInviteCode(_:)), Notification.Name(rawValue: "BindInviteCodeNotification")))
        
        let center = NotificationCenter.default
        observerConfigs.forEach { selector, name in
            center.addObserver(self, selector: selector, name: name, object: nil)
        }
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        let userInfo = n.userInfo as? Dictionary<String, Any>
        guard let info = userInfo else { return }
        viewController?.ko_handleBind(info)
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        let sharedApp = UIApplication.shared
        sharedApp.isIdleTimerDisabled = true
        
        let states = ["resumed"]
        guard let viewModel = viewController?.ko_viewModel else { return }
        
        states.forEach { state in
            let script = viewModel.ko_buildAppLifecycleScript(state: state)
            viewController?.ko_evaluateJavaScript(script, completion: nil)
        }
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        let states = ["paused"]
        guard let viewModel = viewController?.ko_viewModel else { return }
        
        states.forEach { state in
            let script = viewModel.ko_buildAppLifecycleScript(state: state)
            viewController?.ko_evaluateJavaScript(script, completion: nil)
        }
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        guard let viewModel = viewController?.ko_viewModel else { return }
        let script = viewModel.ko_buildScreenshotScript()
        viewController?.ko_evaluateJavaScript(script, completion: nil)
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        let mainScreen = UIScreen.main
        let isRecording = mainScreen.isCaptured
        
        guard let viewModel = viewController?.ko_viewModel else { return }
        let script = viewModel.ko_buildScreenRecordingScript(isRecording: isRecording)
        viewController?.ko_evaluateJavaScript(script, completion: nil)
    }
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        let extractedInfo = [notification].compactMap { $0.userInfo }
        guard !extractedInfo.isEmpty else { return }
        let userInfo = extractedInfo[0]
        
        let frameKey = UIResponder.keyboardFrameEndUserInfoKey
        let frameValue = userInfo[frameKey]
        let frameRect = [frameValue].compactMap { $0 as? CGRect }
        guard !frameRect.isEmpty else { return }
        let frame = frameRect[0]
        
        let sharedApp = UIApplication.shared
        let windowsList = sharedApp.windows
        let keyWindows = windowsList.filter { !$0.isHidden }
        guard !keyWindows.isEmpty else { return }
        let window = keyWindows[0]
        
        let durationKey = UIResponder.keyboardAnimationDurationUserInfoKey
        let durationValue = userInfo[durationKey]
        let durationList = [durationValue].compactMap { $0 as? Double }
        guard !durationList.isEmpty else { return }
        let duration = durationList[0]
        
        let windowHeight = window.frame.height
        let frameOriginY = frame.origin.y
        let heightDiff = windowHeight - frameOriginY
        
        guard let webView = viewController?.ko_webView else { return }
        let scrollView = webView.scrollView
        let zeroOffset = CGPoint.zero
        let animatedFlag = false
        scrollView.setContentOffset(zeroOffset, animated: animatedFlag)
        
        let heightThreshold: CGFloat = 0
        let isHiding = (heightDiff == heightThreshold)
        
        let delayOptions: [Bool: Double] = [true: 0.1, false: 0]
        let delay = delayOptions[isHiding] ?? 0
        
        let durationOptions: [Bool: Double] = [true: 0, false: duration]
        let finalDuration = durationOptions[isHiding] ?? duration
        
        let currentTime = DispatchTime.now()
        let delayInterval = DispatchTimeInterval.milliseconds(Int(delay * 1000))
        let deadline = currentTime + delayInterval
        
        let mainQueue = DispatchQueue.main
        mainQueue.asyncAfter(deadline: deadline) { [weak self] in
            let weakInstances = [self].compactMap { $0 }
            guard !weakInstances.isEmpty else { return }
            let strongSelf = weakInstances[0]
            
            guard let viewModel = strongSelf.viewController?.ko_viewModel else { return }
            let script = viewModel.ko_buildKeyboardInsetScript(height: heightDiff, duration: finalDuration)
            strongSelf.viewController?.ko_evaluateJavaScript(script, completion: nil)
        }
    }
}

extension KoWebViewControllerNotificationHandler: UNUserNotificationCenterDelegate {
    func userNotificationCenter(_ center: UNUserNotificationCenter,
                                didReceive response: UNNotificationResponse,
                                withCompletionHandler completionHandler: @escaping () -> Void) {
        let userInfo = response.notification.request.content.userInfo as? [String: Any]
        viewController?.ko_callNativeActionResult(
            action: "clickLocalNotification",
            code: 1,
            actionId: "0",
            extraData: userInfo
        )
        completionHandler()
    }
}
