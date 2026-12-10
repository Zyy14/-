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
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(ko_notifyScreenshotTaken), name: UIApplication.userDidTakeScreenshotNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_notifyScreenRecordingChanged), name: UIScreen.capturedDidChangeNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleAppBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleAppEnterBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleKeyboardNotification(_:)), name: UIResponder.keyboardWillChangeFrameNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_onBindInviteCode(_:)), name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil)
    }

    func ko_stopObserving() {
        NotificationCenter.default.removeObserver(self)
    }

    @objc private func ko_onBindInviteCode(_ n: Notification) {
        if let info = n.userInfo as? [String: Any] {
            ko_shellOwner?.ko_shellHandleBindMap(info)
        }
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
