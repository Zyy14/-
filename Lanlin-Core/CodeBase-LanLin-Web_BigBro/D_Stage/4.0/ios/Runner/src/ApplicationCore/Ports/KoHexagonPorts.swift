//
//  KoHexagonPorts.swift
//  Runner
//
//  六边形端口（协议）：应用核心依赖抽象，由适配器实现。
//

import Foundation

public protocol KoHttpPostingPort: AnyObject {
    func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoNetworkResponse) -> Void)
}

public protocol KoUserSessionPort: AnyObject {
    func ko_isLoggedIn() -> Bool
    func ko_saveUser(user: KoUser)
    func ko_clearUserSession()
}

public protocol KoConfigFetchingPort: AnyObject {
    func ko_getConfig(completion: @escaping (_ success: Bool) -> Void)
    func ko_getStrategy(completion: @escaping (_ data: [String: Any]) -> Void)
}

public protocol KoLoginCryptoPort: AnyObject {
    func ko_aes128Encrypt(data: [String: Any], key: String) -> String
    func ko_buildRiskParameters() -> [String: Any]
}

/// 只读访问当前应用壳上的配置与运行时字段（由 KoApp 镜像，属性名与 `KoApp` 一致）。
public protocol KoApplicationStateReadingPort: AnyObject {
    var ko_defaultInviteCode: String { get }
    var ko_inviteCodeBind: String { get }
    var ko_inviteCodeLogin: String { get }
    var ko_oauth: String { get }
    var ko_uuid: String { get }
    var ko_config: [String: Any]? { get }
    var ko_strategy: [String: Any]? { get }
    var ko_inWeb: Bool { get }
}

public protocol KoRootWindowNavigatingPort: AnyObject {
    func ko_switchToWebView(bindMap: [String: Any]?)
}

public protocol KoHudPresentingPort: AnyObject {
    func ko_showHud()
    func ko_dismissHud()
}

public protocol KoRemotePushConnectingPort: AnyObject {
    func ko_connectRemotePush()
}

public protocol KoBindInviteNotificationPort: AnyObject {
    func ko_postBindInviteCodeNotification(userInfo: [String: Any]?)
}

/// 应用壳层配置 API 路径与 encKey（属性名与 `KoApp` 一致）。
public protocol KoAppShellMutableConfigPort: AnyObject {
    var ko_encKey: String { get set }
    var ko_getConfig: String { get }
    var ko_getStrategy: String { get }
}

/// 配置仓储写入（委托 KoConfigRepository）。
public protocol KoConfigRepositoryMutatingPort: AnyObject {
    func ko_saveStrategy(strategy: [String: Any])
    func ko_saveEncConfig(encConfig: [String: String])
    func ko_saveConfig(config: [String: Any])
    func ko_parseConfigItems(config: [String: Any])
}

/// 对称解密与 Base64（委托 KoEncryption）。
public protocol KoSymmetricDecryptPort: AnyObject {
    func ko_base64Decode(string: String?) -> String?
    func ko_aesDecryptToJSON(string: String, key: String) -> [String: Any]?
}

/// 登录场景主适配器端口：Presentation 仅依赖此接口驱动配置拉取与认证。
public protocol KoLoginSceneDrivingPort: AnyObject {
    func ko_fetchRemoteAppConfig(completion: @escaping (_ success: Bool) -> Void)
    func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void)
    func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void)
    func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void)
}

/// 登录页所需的邀请码与策略标记（由应用壳 KoApp 承载，属性名与 `KoApp` 一致）。
public protocol KoLoginInviteAndFlagsPort: AnyObject {
    var ko_launchBgName: String { get }
    var ko_inviteCode: String? { get set }
    var ko_forceShowOtherMethod: Bool? { get }
    var ko_showInvite: Bool { get }
    var ko_strategy: [String: Any]? { get }
    var ko_userId: String { get }
    var ko_googleKey: String { get }
    var ko_isNewUser: Bool { get }
}

/// 登录 Presentation 唯一入口：场景用例 + 钥匙串/会话 + 邀请与审核相关壳状态。
public protocol KoLoginPresentationDrivingPort: KoLoginSceneDrivingPort, KoLoginInviteAndFlagsPort {
    func ko_hasHistoricalLoginKeychainEntry() -> Bool
    func ko_clearStoredUserCredential()
    func ko_persistLastLoginIdentifierAfterSuccess()
}

/// 登录成功后分析管线（注册 / Adjust 等）。
public protocol KoLoginAnalyticsTrackingPort: AnyObject {
    func ko_firePostLoginAnalyticsPipeline()
}

public protocol KoLoginLocalizationReadingPort: AnyObject {
    func ko_getCurrentLanguageCode() -> String
}

/// HTTP 头字典（用于 Web 注入配置等）。
public protocol KoHttpRequestHeadersBuildingPort: AnyObject {
    func ko_buildHttpHeadersDictionary() -> [String: String]
}

public protocol KoAnalyticsPurchaseLoggingPort: AnyObject {
    func ko_logPurchaseRevenue(amount: Double, currency: String)
}

/// Web 壳层简单页展示与 AF 转化（字段名与 `KoApp` 一致）。
public protocol KoWebShellSimpleWebAfPort: AnyObject {
    var ko_onSimpleWebShow: ((_ show: Bool) -> Void)? { get set }
    var ko_onAfConversion: (() -> Void)? { get set }
    var ko_afConversion: [String: Any]? { get set }
}

public protocol KoWebSurfaceStatePort: AnyObject {
    var ko_inWeb: Bool { get set }
    var ko_bStartupBgName: String { get }
    var ko_appId: String { get }
}

public protocol KoWebLanguageApplyingPort: AnyObject {
    func ko_applyLanguageCode(_ code: String)
}

public protocol KoWebAnalyticsCreateOrderTrackingPort: AnyObject {
    func ko_trackCreateOrderCreation()
}

public protocol KoWebIapCheckoutPort: AnyObject {
    func ko_warmInAppPurchaseStack()
    func ko_configureOrderJsonLogSink(_ handler: @escaping (String) -> Void)
    func ko_executePurchase(parameters: [String: String], completion: @escaping (_ status: String, _ payload: Any?) -> Void)
}

/// Web 主界面宿主（ViewController）向编排层暴露的 UI / WebView 能力。
public protocol KoWebBridgeHostSurfacePort: AnyObject {
    func ko_evaluateJavaScriptForBridge(_ script: String, completion: (() -> Void)?)
    func ko_updateEdgePanForBridge(enable: Bool, leftEdge: Bool)
    func ko_performDidMoveToMainPageSequenceForBridge()
    func ko_presentSafariForBridge(url: URL)
    func ko_openExternalURLForBridge(url: URL)
    func ko_presentAppSettingsForBridge()
    func ko_presentAppStoreReviewForBridge()
    func ko_presentSimpleAlertForBridge(message: String)
    func ko_presentNetworkSettingsAlertForBridge()
    func ko_navigateInternalWebForBridge(data: [String: String])
    func ko_emitNativeActionJavaScriptForBridge(action: String, code: Int, actionId: String, extraData: [String: Any]?)
    func ko_runLocalNotificationBridgeFlow(title: String, content: String, payload: String, actionId: String)
    func ko_runShareToNotesBridgeFlow(text: String, actionId: String)
    func ko_runSaveQrImageBridgeFlow(width: CGFloat, qrUrl: String, text: String, actionId: String)
    func ko_switchToLoginScreenForBridge()
}

/// Web 主界面 Presentation 入口：壳状态、会话清理、静默登录、语言、IAP 与分析。
public protocol KoWebPresentationDrivingPort: AnyObject {
    func ko_webShellViewDidLoad()
    func ko_webShellDeinitCleanup()
    func ko_startupSplashImageAssetName() -> String
    func ko_appStoreListingIdentifier() -> String
    func ko_clearUserSessionForLogout()
    func ko_clearUserSessionForToC()
    func ko_runSilenceReLogin(completion: @escaping (_ data: [String: Any]) -> Void)
    func ko_applyWebLanguageCode(_ code: String)
    func ko_trackCreateOrderAnalyticsEvent()
    func ko_configureIapOrderJsonSink(_ handler: @escaping (String) -> Void)
    func ko_startIapPurchase(parameters: [String: String], completion: @escaping (_ status: String, _ payload: Any?) -> Void)
}
