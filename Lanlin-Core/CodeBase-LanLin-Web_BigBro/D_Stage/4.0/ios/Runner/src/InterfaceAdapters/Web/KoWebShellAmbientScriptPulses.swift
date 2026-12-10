//
//  KoWebShellAmbientScriptPulses.swift
//  Runner
//
//  系统态 → H5 脚本的脉冲式投递，由独立类型承载，避免 VC extension 内重复拼脚本与 evaluate 样板。
//

import UIKit

final class KoWebShellAmbientScriptPulses {

    private init() {}

    static func ko_routeDeferredBindSurface(_ info: [String: Any], surface: KoWebViewController) {
        guard let js = surface.ko_viewModel.ko_handleBind(info) else { return }
        if surface.ko_didMoveToMain {
            KoWebShellInlineScriptCourier.ko_run(on: surface.ko_webView, script: js, completion: nil)
        } else {
            surface.ko_jsWhenMoveToMain = js
        }
    }

    static func ko_pulseForegroundResume(on surface: KoWebViewController) {
        UIApplication.shared.isIdleTimerDisabled = true
        let jsScript = surface.ko_viewModel.ko_buildAppLifecycleScript(state: "resumed")
        KoWebShellInlineScriptCourier.ko_run(on: surface.ko_webView, script: jsScript, completion: nil)
    }

    static func ko_pulseBackgroundPause(on surface: KoWebViewController) {
        let jsScript = surface.ko_viewModel.ko_buildAppLifecycleScript(state: "paused")
        KoWebShellInlineScriptCourier.ko_run(on: surface.ko_webView, script: jsScript, completion: nil)
    }

    static func ko_pulseScreenshotSignal(on surface: KoWebViewController) {
        let jsScript = surface.ko_viewModel.ko_buildScreenshotScript()
        KoWebShellInlineScriptCourier.ko_run(on: surface.ko_webView, script: jsScript, completion: nil)
    }

    static func ko_pulseCapturePipelineChange(on surface: KoWebViewController) {
        let isRecording = UIScreen.main.isCaptured
        let jsScript = surface.ko_viewModel.ko_buildScreenRecordingScript(isRecording: isRecording)
        KoWebShellInlineScriptCourier.ko_run(on: surface.ko_webView, script: jsScript, completion: nil)
    }

    static func ko_pulseNativeActionEnvelope(
        action: String,
        code: Int,
        actionId: String,
        extraData: [String: Any]?,
        surface: KoWebViewController
    ) {
        guard let jsString = surface.ko_viewModel.ko_buildNativeActionResult(
            action: action,
            code: code,
            actionId: actionId,
            extraData: extraData
        ) else {
            return
        }
        DispatchQueue.main.async { [weak surface] in
            guard let surface = surface else { return }
            KoWebShellInlineScriptCourier.ko_run(on: surface.ko_webView, script: jsString, completion: nil)
        }
    }
}
