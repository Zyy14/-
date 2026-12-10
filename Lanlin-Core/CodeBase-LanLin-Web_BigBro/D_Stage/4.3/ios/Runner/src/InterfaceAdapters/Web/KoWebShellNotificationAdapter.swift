//
//  KoWebShellNotificationAdapter.swift
//  Runner
//
//  系统通知订阅从 VC 拆出；事件仍回抛给 `KoWebViewController` 执行 JS 与 ViewModel。
//

import UIKit

final class KoWebShellNotificationAdapter {

    weak var ko_shellOwner: KoWebViewController?

    func ko_startObserving() {
        ko_registerSecurityObservers()
        ko_registerLifecycleObservers()
        ko_registerInputObservers()
        ko_registerBusinessObservers()
    }

    func ko_stopObserving() {
        NotificationCenter.default.removeObserver(self)
    }

    /// 安全防护类通知：截屏、录屏
    private func ko_registerSecurityObservers() {
        let pairs: [(Notification.Name, Selector)] = [
            (UIApplication.userDidTakeScreenshotNotification, #selector(ko_notifyScreenshotTaken)),
            (UIScreen.capturedDidChangeNotification, #selector(ko_notifyScreenRecordingChanged))
        ]
        ko_applyObservers(pairs)
    }

    /// App 生命周期类通知：前台、后台
    private func ko_registerLifecycleObservers() {
        let pairs: [(Notification.Name, Selector)] = [
            (UIApplication.didBecomeActiveNotification, #selector(ko_handleAppBecomeActive)),
            (UIApplication.didEnterBackgroundNotification, #selector(ko_handleAppEnterBackground))
        ]
        ko_applyObservers(pairs)
    }

    /// 键盘输入类通知
    private func ko_registerInputObservers() {
        let pairs: [(Notification.Name, Selector)] = [
            (UIResponder.keyboardWillChangeFrameNotification, #selector(ko_handleKeyboardNotification(_:)))
        ]
        ko_applyObservers(pairs)
    }

    /// 业务自定义通知：邀请码绑定
    private func ko_registerBusinessObservers() {
        let pairs: [(Notification.Name, Selector)] = [
            (Notification.Name(rawValue: "BindInviteCodeNotification"), #selector(ko_onBindInviteCode(_:)))
        ]
        ko_applyObservers(pairs)
    }

    /// 批量注册通知监听
    private func ko_applyObservers(_ pairs: [(Notification.Name, Selector)]) {
        let center = NotificationCenter.default
        pairs.forEach { center.addObserver(self, selector: $0.1, name: $0.0, object: nil) }
    }

    @objc private func ko_onBindInviteCode(_ n: Notification) {
        guard let info = n.userInfo as? [String: Any] else { return }
        ko_shellOwner?.ko_shellHandleBindMap(info)
    }

    @objc private func ko_handleAppBecomeActive() {
        ko_shellOwner?.ko_shellOnAppBecameActive()
    }

    @objc private func ko_handleAppEnterBackground() {
        ko_shellOwner?.ko_shellOnAppEnteredBackground()
    }

    @objc private func ko_notifyScreenshotTaken() {
        ko_shellOwner?.ko_shellOnScreenshotTaken()
    }

    @objc private func ko_notifyScreenRecordingChanged() {
        ko_shellOwner?.ko_shellOnScreenRecordingChanged()
    }

    @objc private func ko_handleKeyboardNotification(_ notification: Notification) {
        ko_shellOwner?.ko_shellOnKeyboardFrameChange(notification)
    }
}
