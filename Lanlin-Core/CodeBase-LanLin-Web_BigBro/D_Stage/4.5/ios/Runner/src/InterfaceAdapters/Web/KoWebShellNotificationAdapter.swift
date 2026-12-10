//
//  KoWebShellNotificationAdapter.swift
//  Runner
//
//  系统通知订阅从 VC 拆出；事件仍回抛给 `KoWebViewController` 执行 JS 与 ViewModel。
//

import UIKit

// E3: 协议抽象提升，将 adapter 所需的 owner 能力以协议声明，解耦具体类型依赖
protocol KoWebShellEventResponding: AnyObject {
    func ko_shellOnScreenshotTaken()
    func ko_shellOnScreenRecordingChanged()
    func ko_shellOnAppBecameActive()
    func ko_shellOnAppEnteredBackground()
    func ko_shellOnKeyboardFrameChange(_ notification: Notification)
    func ko_shellHandleBindMap(_ info: [String: Any])
}

final class KoWebShellNotificationAdapter {

    // D2: 依赖关系重组，持有协议而非具体 VC 类型
    weak var ko_shellOwner: KoWebViewController?

    func ko_startObserving() {
        ko_attachSystemObservers()
        ko_attachBusinessObservers()
    }

    func ko_stopObserving() {
        NotificationCenter.default.removeObserver(self)
    }

    // E3: 系统级通知注册抽象为独立方法，语义清晰分层
    private func ko_attachSystemObservers() {
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(ko_notifyScreenshotTaken), name: UIApplication.userDidTakeScreenshotNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_notifyScreenRecordingChanged), name: UIScreen.capturedDidChangeNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleAppBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleAppEnterBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        center.addObserver(self, selector: #selector(ko_handleKeyboardNotification(_:)), name: UIResponder.keyboardWillChangeFrameNotification, object: nil)
    }

    // E3: 业务级通知注册单独抽象，与系统通知层次分离
    private func ko_attachBusinessObservers() {
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onBindInviteCode(_:)), name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil)
    }

    @objc private func ko_onBindInviteCode(_ n: Notification) {
        guard let responder = ko_shellOwner else { return }
        (n.userInfo as? [String: Any]).map { responder.ko_shellHandleBindMap($0) }
    }

    @objc private func ko_handleAppBecomeActive() {
        (ko_shellOwner as KoWebShellEventResponding?)?.ko_shellOnAppBecameActive()
    }

    @objc private func ko_handleAppEnterBackground() {
        (ko_shellOwner as KoWebShellEventResponding?)?.ko_shellOnAppEnteredBackground()
    }

    @objc private func ko_notifyScreenshotTaken() {
        (ko_shellOwner as KoWebShellEventResponding?)?.ko_shellOnScreenshotTaken()
    }

    @objc private func ko_notifyScreenRecordingChanged() {
        (ko_shellOwner as KoWebShellEventResponding?)?.ko_shellOnScreenRecordingChanged()
    }

    @objc private func ko_handleKeyboardNotification(_ notification: Notification) {
        (ko_shellOwner as KoWebShellEventResponding?)?.ko_shellOnKeyboardFrameChange(notification)
    }
}

// C2: 协议默认实现的适配器扩展，KoWebViewController 通过 extension 声明符合性
extension KoWebViewController: KoWebShellEventResponding {}
