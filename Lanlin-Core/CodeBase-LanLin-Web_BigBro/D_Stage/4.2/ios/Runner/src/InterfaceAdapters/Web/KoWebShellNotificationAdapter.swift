//
//  KoWebShellNotificationAdapter.swift
//  Runner
//
//  系统通知订阅从 VC 拆出；事件仍回抛给 `KoWebViewController` 执行 JS 与 ViewModel。
//

import UIKit

// MARK: - 通知描述符

private struct KoNotificationBinding {
    let name: Notification.Name
    let handler: (KoWebViewController, Notification) -> Void
}

final class KoWebShellNotificationAdapter {

    weak var ko_shellOwner: KoWebViewController?

    /// 通知名 → 处理闭包 的分发表
    private var ko_bindingTable: [String: KoNotificationBinding] = [:]

    func ko_startObserving() {
        ko_buildBindingTable()
        ko_bindingTable.values.forEach { binding in
            NotificationCenter.default.addObserver(
                self,
                selector: #selector(ko_dispatchNotification(_:)),
                name: binding.name,
                object: nil
            )
        }
    }

    func ko_stopObserving() {
        NotificationCenter.default.removeObserver(self)
        ko_bindingTable.removeAll()
    }

    // MARK: - Private

    /// 构建通知名 → 处理闭包 的分发表
    private func ko_buildBindingTable() {
        let screenshotBinding = KoNotificationBinding(
            name: UIApplication.userDidTakeScreenshotNotification
        ) { vc, _ in
            vc.ko_shellOnScreenshotTaken()
        }
        let recordingBinding = KoNotificationBinding(
            name: UIScreen.capturedDidChangeNotification
        ) { vc, _ in
            vc.ko_shellOnScreenRecordingChanged()
        }
        let activeBinding = KoNotificationBinding(
            name: UIApplication.didBecomeActiveNotification
        ) { vc, _ in
            vc.ko_shellOnAppBecameActive()
        }
        let backgroundBinding = KoNotificationBinding(
            name: UIApplication.didEnterBackgroundNotification
        ) { vc, _ in
            vc.ko_shellOnAppEnteredBackground()
        }
        let keyboardBinding = KoNotificationBinding(
            name: UIResponder.keyboardWillChangeFrameNotification
        ) { vc, n in
            vc.ko_shellOnKeyboardFrameChange(n)
        }
        let inviteBinding = KoNotificationBinding(
            name: Notification.Name(rawValue: "BindInviteCodeNotification")
        ) { vc, n in
            if let info = n.userInfo as? [String: Any] {
                vc.ko_shellHandleBindMap(info)
            }
        }
        let bindings: [KoNotificationBinding] = [
            screenshotBinding, recordingBinding, activeBinding,
            backgroundBinding, keyboardBinding, inviteBinding
        ]
        ko_bindingTable = bindings.reduce(into: [:]) { table, b in
            table[b.name.rawValue] = b
        }
    }

    /// 统一分发入口，查表后执行对应处理闭包
    @objc private func ko_dispatchNotification(_ notification: Notification) {
        guard let owner = ko_shellOwner,
              let binding = ko_bindingTable[notification.name.rawValue] else { return }
        binding.handler(owner, notification)
    }
}
