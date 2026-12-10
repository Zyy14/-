//
//  KoWebShellNotificationAdapter.swift
//  Runner
//
//  系统通知订阅从 VC 拆出；事件仍回抛给 `KoWebViewController` 执行 JS 与 ViewModel。
//

import UIKit

// MARK: - 通知路由段描述

/// 无载荷通知路由段
private struct KoPlainRoute {
    let name: Notification.Name
    let selector: Selector
}

/// 有载荷通知路由段
private struct KoPayloadRoute {
    let name: Notification.Name
    let selector: Selector
}

// MARK: -

final class KoWebShellNotificationAdapter {

    weak var ko_shellOwner: KoWebViewController?

    // MARK: - 路由表构建

    /// 构建无载荷通知路由段列表
    private func ko_buildPlainRoutes() -> [KoPlainRoute] {
        var routes = [KoPlainRoute]()
        routes.append(KoPlainRoute(name: UIApplication.userDidTakeScreenshotNotification,
                                   selector: #selector(ko_notifyScreenshotTaken)))
        routes.append(KoPlainRoute(name: UIScreen.capturedDidChangeNotification,
                                   selector: #selector(ko_notifyScreenRecordingChanged)))
        routes.append(KoPlainRoute(name: UIApplication.didBecomeActiveNotification,
                                   selector: #selector(ko_handleAppBecomeActive)))
        routes.append(KoPlainRoute(name: UIApplication.didEnterBackgroundNotification,
                                   selector: #selector(ko_handleAppEnterBackground)))
        return routes
    }

    /// 构建有载荷通知路由段列表
    private func ko_buildPayloadRoutes() -> [KoPayloadRoute] {
        var routes = [KoPayloadRoute]()
        routes.append(KoPayloadRoute(name: UIResponder.keyboardWillChangeFrameNotification,
                                     selector: #selector(ko_handleKeyboardNotification(_:))))
        routes.append(KoPayloadRoute(name: Notification.Name(rawValue: "BindInviteCodeNotification"),
                                     selector: #selector(ko_onBindInviteCode(_:))))
        return routes
    }

    // MARK: - 生命周期

    func ko_startObserving() {
        
        ko_registerPlainRoutes(ko_buildPlainRoutes())
        ko_registerPayloadRoutes(ko_buildPayloadRoutes())
    }

    func ko_stopObserving() {
        NotificationCenter.default.removeObserver(self)
    }

    // MARK: - 注册分发层

    /// 批量注册无载荷通知段
    private func ko_registerPlainRoutes(_ routes: [KoPlainRoute]) {
        let center = NotificationCenter.default
        for route in routes {
            center.addObserver(self, selector: route.selector, name: route.name, object: nil)
        }
    }

    /// 批量注册有载荷通知段
    private func ko_registerPayloadRoutes(_ routes: [KoPayloadRoute]) {
        let center = NotificationCenter.default
        for route in routes {
            center.addObserver(self, selector: route.selector, name: route.name, object: nil)
        }
    }

    // MARK: - 通知处理

    @objc private func ko_onBindInviteCode(_ n: Notification) {
        
        guard let raw = n.userInfo else { return }
        ko_dispatchPayloadNotification(raw)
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

    // MARK: - 中介分发

    /// 将有载荷的通知 userInfo 路由给 owner；返回是否已被上层处理
    @discardableResult
    private func ko_dispatchPayloadNotification(_ userInfo: [AnyHashable: Any]) -> Bool {
        guard let info = userInfo as? [String: Any] else { return false }
        ko_shellOwner?.ko_shellHandleBindMap(info)
        return true
    }
}
