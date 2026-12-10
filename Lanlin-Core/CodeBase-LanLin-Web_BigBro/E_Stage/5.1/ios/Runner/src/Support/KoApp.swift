//
//  KoApp.swift
//  FlutterWebTest
//
//  Created by waibao on 2025/5/30.
//
// big 5.0base

import Foundation
import Security

public class KoApp: NSObject {
    @objc public static let `default` = KoApp()
    
    /*********** 测试环境用 **************/
    // 接口路径测试
    public let ko_logLiveChat = "/log/liveChatPostV2"
    public let ko_getConfig = "/config/getAppConfigPostV2"
    public let ko_getStrategy = "/config/getStrategyPostV2"
    public let ko_oauth = "/security/oauth"
    public let ko_createRecharge = "/coin/recharge/create"
    public let ko_paymentRecharge = "/coin/recharge/payment/ipa"
    public let ko_ascribeRecordReqs = "/hit/ascribeRecordReqs"
    public let ko_getRCToken = "/user/rongcloud/tokenPostV2"
    public let ko_inviteCodeLogin = "/security/customCode"
    public let ko_inviteCodeBind = "/user/inviteCode/bindV2"
    // 域名测试
    public let ko_app = "https://test-app.bigegg.work"
    public let ko_im = "https://test-im.bigegg.work"
    public let ko_log = "https://test-log.bigegg.work"
    public var ko_privacy = "https://h5.bigegg.work/privacyPolicy.html"
    public var ko_terms = "https://h5.bigegg.work/termConditions.html"
    // 包名
    public var ko_pkg: String {
        let identifier = Bundle.main.bundleIdentifier
        return identifier != nil ? identifier! : ""
    }
    // 版本号
    public var ko_appVersion: String {
        let raw = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString")
        return (raw as? String) ?? ""
    }
    // appID
    public var ko_appId = "6744892295"
    // web测试
    public let ko_appWebUrl = "https://test-h5.bigegg.work/h5_web/bigbro/"
    // AJ测试
    // AJ App token
    public var ko_ajToken = "hewhqhygv8qo"
    // AJ 购买 token
    public var ko_ajPurchaseToken = "feb9rb"
    // Adjust 登录token
    public var ko_ajLoginToken = "gswr9d"
    // Adjust 注册token
    public var ko_ajRegisterToken = "t70glc"
    // Adjust 创建订单token
    public var ko_ajCreateOrderToken = "p1tykf"
    // 审核邀请码
    public let ko_defaultInviteCode = "FRENCH2025"
    // AF App token
    public var ko_afKey = "CdDZvp4YUUuK885HKLoezU"
    

    
    /// 图片名
    public let ko_roundLogoName = "LogoRound"
    public let ko_launchBgName = "LaunchImage"
    public let ko_bStartupBgName = "StartupImage.webp"
    
    
    public var ko_isNewUser = false
    // [用户id]
    public var ko_userId: String = KoApp.ko_extractUserField()
    public var ko_user: [String: Any]? = UserDefaults.standard.dictionary(forKey: "user_info")
    public var ko_token: String = UserDefaults.standard.string(forKey: "token") ?? ""
    public var ko_encConfig: [String: Any]?
    public var ko_config: [String: Any]?
    public var ko_strategy: [String: Any]?
    public var ko_afConversion: [String: Any]?
    public var ko_afVersion: String?
    public var ko_onAfConversion: (() -> Void)?
    public var ko_onSimpleWebShow: ((_ show: Bool) -> Void)?
    public var ko_uuid: String = KoApp.ko_acquirePersistedDeviceId()
    public var ko_encKey: String = ""
    public var ko_rc_area_code: String = ""
    public var ko_configFbId: String = ""
    public var ko_configFbToken: String = ""
    public var ko_attribution_sdk: String = ""
    public var ko_webIndexUrl: String?
    public var ko_ajData: [String: String]?
    public var ko_ajVersion: String?
    public var ko_inviteCode: String?
    public var ko_forceShowOtherMethod: Bool?
    public var ko_inWeb = false
    public var ko_googleKey = ""
    
    // showInvite 的值是否匹配成功
    // 匹配成功则表示当前是审核模式
    public var ko_showInvite: Bool = false

    public var ko_isReviewPkg: Bool {
        return ko_showInvite
    }
    
    /// 通过回调分发获取或创建设备标识
    private static func ko_acquirePersistedDeviceId() -> String {
        var resolvedId: String = ""
        let onResolved: (String) -> Void = { resolvedId = $0 }
        let adapter = KoKeychainAdapter.ko_shared
        if let cached = adapter.ko_read(key: "device-id") {
            onResolved(cached)
        } else {
            let generated = UUID().uuidString
            adapter.ko_save(value: generated, key: "device-id")
            onResolved(generated)
        }
        return resolvedId
    }
    
    /// 逐步类型解析提取用户标识
    private static func ko_extractUserField() -> String {
        let defaults = UserDefaults.standard
        let raw = defaults.object(forKey: "user_info")
        if let info = raw as? [String: Any] {
            return (info["userId"] as? String) ?? ""
        }
        return ""
    }
}
