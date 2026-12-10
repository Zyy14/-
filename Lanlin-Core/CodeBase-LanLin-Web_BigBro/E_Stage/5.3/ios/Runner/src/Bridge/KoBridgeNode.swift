//
//  KoBridgeNode.swift
//  Runner
//

import Foundation

protocol KoBridgeNodeProtocol: AnyObject {
    func ko_canHandle(name: String) -> Bool
    func ko_handle(name: String, body: Any, context: KoBridgeContext)
}

// Script and page level abilities offered by the web host.
protocol KoBridgeScriptHosting: AnyObject {
    func ko_evaluateJavaScript(_ script: String, completion: (() -> Void)?)
    func ko_updateEdgePanGesture(enable: Bool, type: Bool)
    func ko_didMoveToMainPage()
}

// Routing and presentation abilities offered by the web host.
protocol KoBridgeRouteHosting: AnyObject {
    func ko_presentSafari(url: URL)
    func ko_openExternalURL(url: URL)
    func ko_presentAppSettings()
    func ko_presentAppStoreReview()
    func ko_presentSimpleAlert(message: String)
    func ko_presentNetworkSettingsAlert()
    func ko_navigateInternalWeb(data: [String: String])
    func ko_switchToLoginScreen()
}

// Commerce, session and system service abilities offered by the web host.
protocol KoBridgeServiceHosting: AnyObject {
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

protocol KoBridgeHostProtocol: AnyObject, KoBridgeScriptHosting, KoBridgeRouteHosting, KoBridgeServiceHosting {}

class KoBridgeContext {

    // Groups every hook injected by the host side into one storage unit.
    private struct KoHookBox {
        var ko_scriptHook: ((String) -> Void)?
        var ko_actionHook: ((String, Int, String, [String: Any]?) -> Void)?
        var ko_reachHook: ((@escaping (Bool) -> Void) -> Void)?
        var ko_loginHook: (([String: Any]) -> (success: Bool, message: String?, jsScript: String?))?
        var ko_iapLogHook: ((String) -> String)?
    }

    private var ko_hookBox = KoHookBox()

    weak var ko_host: KoBridgeHostProtocol?

    var ko_evaluateJS: ((String) -> Void)? {
        get { return ko_hookBox.ko_scriptHook }
        set { ko_hookBox.ko_scriptHook = newValue }
    }

    var ko_emitNativeAction: ((String, Int, String, [String: Any]?) -> Void)? {
        get { return ko_hookBox.ko_actionHook }
        set { ko_hookBox.ko_actionHook = newValue }
    }

    var ko_isNetworkAvailable: ((@escaping (Bool) -> Void) -> Void)? {
        get { return ko_hookBox.ko_reachHook }
        set { ko_hookBox.ko_reachHook = newValue }
    }

    var ko_handleLoginResponse: (([String: Any]) -> (success: Bool, message: String?, jsScript: String?))? {
        get { return ko_hookBox.ko_loginHook }
        set { ko_hookBox.ko_loginHook = newValue }
    }

    var ko_buildIapLogScript: ((String) -> String)? {
        get { return ko_hookBox.ko_iapLogHook }
        set { ko_hookBox.ko_iapLogHook = newValue }
    }

    init() {}
}
