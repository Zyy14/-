//
//  KoWebShellKeyboardTelemetryChannel.swift
//  Runner
//
//  键盘几何与 H5 inset 脚本链路外置，弱化「VC 里直接算 frame」的常见形态。
//

import UIKit

final class KoWebShellKeyboardTelemetryChannel {

    private init() {}

    static func ko_applyKeyboardFrameNotification(_ notification: Notification, on surface: KoWebViewController) {
        guard
            let userInfo = notification.userInfo,
            let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
            let window = KoWebShellForegroundWindowLocator.ko_resolveKeyWindow(),
            let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return }

        let height = window.frame.height - endFrame.origin.y
        surface.ko_webView.scrollView.setContentOffset(.zero, animated: false)

        let delaySeconds: TimeInterval = height == 0 ? 0.1 : 0
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delaySeconds) { [weak surface] in
            guard let surface = surface else { return }
            let resolvedDuration = height == 0 ? 0 : duration
            let jsScript = surface.ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: resolvedDuration)
            KoWebShellInlineScriptCourier.ko_run(on: surface.ko_webView, script: jsScript, completion: nil)
        }
    }
}
