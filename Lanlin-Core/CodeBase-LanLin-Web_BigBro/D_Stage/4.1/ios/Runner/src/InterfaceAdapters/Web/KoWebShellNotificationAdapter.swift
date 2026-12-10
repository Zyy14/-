//
//  KoWebShellNotificationAdapter.swift
//  Runner
//
//  系统通知订阅从 VC 拆出；事件仍回抛给 `KoWebViewController` 执行 JS 与 ViewModel。
//

import UIKit

final class KoWebShellNotificationAdapter {

    weak var ko_shellOwner: KoWebViewController?

    /// 注册项：(通知名, 选择器) 配置表，驱动批量订阅
    private var ko_registrationMap: [(Notification.Name, Selector)] {
        return [
            (UIApplication.userDidTakeScreenshotNotification,    #selector(ko_notifyScreenshotTaken)),
            (UIScreen.capturedDidChangeNotification,             #selector(ko_notifyScreenRecordingChanged)),
            (UIApplication.didBecomeActiveNotification,          #selector(ko_handleAppBecomeActive)),
            (UIApplication.didEnterBackgroundNotification,       #selector(ko_handleAppEnterBackground)),
            (UIResponder.keyboardWillChangeFrameNotification,    #selector(ko_handleKeyboardNotification(_:))),
            (Notification.Name(rawValue: "BindInviteCodeNotification"), #selector(ko_onBindInviteCode(_:))),
        ]
    }

    func ko_startObserving() {
        /* 原实现保留：
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(ko_notifyScreenshotTaken), name: UIApplication.userDidTakeScreenshotNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_notifyScreenRecordingChanged), name: UIScreen.capturedDidChangeNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleAppBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleAppEnterBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleKeyboardNotification(_:)), name: UIResponder.keyboardWillChangeFrameNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_onBindInviteCode(_:)), name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil)
        */
        ko_registrationMap.forEach { name, sel in
            NotificationCenter.default.addObserver(self, selector: sel, name: name, object: nil)
        }
    }

    func ko_stopObserving() {
        NotificationCenter.default.removeObserver(self)
    }

    @objc private func ko_onBindInviteCode(_ n: Notification) {
        /* 原实现保留：
        if let info = n.userInfo as? [String: Any] {
            ko_shellOwner?.ko_shellHandleBindMap(info)
        }
        */
        (n.userInfo as? [String: Any]).map { info in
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
