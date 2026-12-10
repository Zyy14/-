//
//  KoBridgeNode.swift
//  Runner
//

import Foundation

protocol KoBridgeNodeProtocol: AnyObject {
    func ko_canHandle(name: String) -> Bool
    func ko_handle(name: String, body: Any, context: KoBridgeContext)
}

// surface abilities: script evaluation, gestures, presentation and routing
protocol KoBridgeSurfaceProtocol: AnyObject {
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
}

// trade abilities: purchase flow plus analytics hooks
protocol KoBridgeTradeProtocol: AnyObject {
    func ko_startIapPurchase(parameters: [String: String], completion: @escaping (String, Any?) -> Void)
    func ko_configureIapLogSink(handler: @escaping (String) -> Void)
    func ko_trackCreateOrder()
    func ko_logPurchase(data: [String: Any])
}

// service abilities: system features, session and locale management
protocol KoBridgeServiceProtocol: AnyObject {
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void)
    func ko_shareToNotes(text: String, actionId: String)
    func ko_saveQrImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void)
    func ko_runSilenceReLogin(completion: @escaping ([String: Any]) -> Void)
    func ko_applyLanguageCode(_ code: String)
    func ko_clearUserSessionForToC()
}

protocol KoBridgeHostProtocol: KoBridgeSurfaceProtocol, KoBridgeTradeProtocol, KoBridgeServiceProtocol {}

// aggregated storage holding every callback hook a context carries
final class KoBridgeHookSlots {
    var ko_scriptSink: ((String) -> Void)?
    var ko_actionSink: ((String, Int, String, [String: Any]?) -> Void)?
    var ko_reachabilityProbe: ((@escaping (Bool) -> Void) -> Void)?
    var ko_loginDecoder: (([String: Any]) -> (success: Bool, message: String?, jsScript: String?))?
    var ko_iapScriptMaker: ((String) -> String)?
}

class KoBridgeContext {
    weak var ko_host: KoBridgeHostProtocol?

    private let ko_slots = KoBridgeHookSlots()

    var ko_evaluateJS: ((String) -> Void)? {
        get { return ko_slots.ko_scriptSink }
        set { ko_slots.ko_scriptSink = newValue }
    }

    var ko_emitNativeAction: ((String, Int, String, [String: Any]?) -> Void)? {
        get { return ko_slots.ko_actionSink }
        set { ko_slots.ko_actionSink = newValue }
    }

    var ko_isNetworkAvailable: ((@escaping (Bool) -> Void) -> Void)? {
        get { return ko_slots.ko_reachabilityProbe }
        set { ko_slots.ko_reachabilityProbe = newValue }
    }

    var ko_handleLoginResponse: (([String: Any]) -> (success: Bool, message: String?, jsScript: String?))? {
        get { return ko_slots.ko_loginDecoder }
        set { ko_slots.ko_loginDecoder = newValue }
    }

    var ko_buildIapLogScript: ((String) -> String)? {
        get { return ko_slots.ko_iapScriptMaker }
        set { ko_slots.ko_iapScriptMaker = newValue }
    }

    init() {}
}
