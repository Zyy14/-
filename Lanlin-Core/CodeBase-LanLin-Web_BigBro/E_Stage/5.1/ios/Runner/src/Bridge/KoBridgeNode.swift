//
//  KoBridgeNode.swift
//  Runner
//

import Foundation

protocol KoBridgeNodeProtocol: AnyObject {
    func ko_canHandle(name: String) -> Bool
    func ko_handle(name: String, body: Any, context: KoBridgeContext)
}

protocol KoBridgeHostProtocol: AnyObject {
    func ko_evaluateJavaScript(_ script: String, completion: (() -> Void)?)
    func ko_updateEdgePanGesture(enable: Bool, type: Bool)
    func ko_didMoveToMainPage()
    func ko_presentSafari(url: URL)
    func ko_openExternalURL(url: URL)
    func ko_presentAppSettings()
    func ko_presentAppStoreReview()
    func ko_presentSimpleAlert(message: String)
    func ko_presentNetworkSettingsAlert()
    func ko_navigateInternalWeb(data: [String: String])
    func ko_switchToLoginScreen()
    func ko_startIapPurchase(parameters: [String: String], completion: @escaping (String, Any?) -> Void)
    func ko_configureIapLogSink(handler: @escaping (String) -> Void)
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void)
    func ko_shareToNotes(text: String, actionId: String)
    func ko_saveQrImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void)
    func ko_runSilenceReLogin(completion: @escaping ([String: Any]) -> Void)
    func ko_trackCreateOrder()
    func ko_logPurchase(data: [String: Any])
    func ko_applyLanguageCode(_ code: String)
    func ko_clearUserSessionForToC()
}

class KoBridgeContext {
    weak var ko_host: KoBridgeHostProtocol?
    var ko_evaluateJS: ((String) -> Void)?
    var ko_emitNativeAction: ((String, Int, String, [String: Any]?) -> Void)?
    var ko_isNetworkAvailable: ((@escaping (Bool) -> Void) -> Void)?
    var ko_handleLoginResponse: (([String: Any]) -> (success: Bool, message: String?, jsScript: String?))?
    var ko_buildIapLogScript: ((String) -> String)?

    init() {}

    /// Unified JS evaluation with closure-first fallback to host
    func ko_flushScript(_ script: String) {
        guard !script.isEmpty else { return }
        if let directEval = ko_evaluateJS {
            directEval(script)
            return
        }
        ko_host?.ko_evaluateJavaScript(script, completion: nil)
    }
}
