//
//  KoApp.swift
//  FlutterWebTest
//
//  Created by waibao on 2025/5/30.
//
// 2026.04.01_v4.0base_1刘泽荣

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
        return Bundle.main.bundleIdentifier ?? ""
//        return "xyz.bigegg.commandos"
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
    
    
    
    /*********** 正式环境用 **************/
    // 接口路径正式
//    public let ko_logLiveChat = "/log/liveChatPostV2"
//    public let ko_getConfig = "/config/getAppConfigPostV2"
//    public let ko_getStrategy = "/config/getStrategyPostV2"
//    public let ko_oauth = "/security/oauth"
//    public let ko_createRecharge = "/coin/recharge/create"
//    public let ko_paymentRecharge = "/coin/recharge/payment/ipa"
//    public let ko_ascribeRecordReqs = "/hit/ascribeRecordReqs"
//    public let ko_getRCToken = "/user/rongcloud/tokenPostV2"
//    public let ko_inviteCodeLogin = "/security/customCode"
//    public let ko_inviteCodeBind = "/user/inviteCode/bindV2"
//    // 域名测试
//    public let ko_app = "https://test-app.bigegg.work"
//    public let ko_im = "https://test-im.bigegg.work"
//    public let ko_log = "https://test-log.bigegg.work"
//    public let ko_privacy = "https://h5.bigegg.work/privacyPolicy.html"
//    public let ko_terms = "https://h5.bigegg.work/termConditions.html"
//
//    // 包名
//    public var ko_pkg: String {
//        return Bundle.main.bundleIdentifier ?? ""
//        return "" // 包名正式
//    }
//
//   // appId正式
//    public let ko_appId = ""
//
//   // web正式
//    public let ko_appWebUrl = "https://test-h5.bigegg.work/h5_web/bigbro/"
//
//   // AJ正式
//   // AJ App token
//    public let ko_ajToken = ""
//    // AJ 购买 token
//    public let ko_ajPurchaseToken = ""
//    // Adjust 登录token
//    public let ko_ajLoginToken = ""
//    // Adjust 注册token
//    public let ko_ajRegisterToken = ""
//    // Adjust 创建订单token
//    public let ko_ajCreateOrderToken = ""
//
//    // 审核邀请码
//    public let ko_defaultInviteCode = "FRENCH2025"
//    
//    // AF App token
//    public let ko_afKey = ""
    

    /// 图片名
    public let ko_roundLogoName = "LogoRound"
    public let ko_launchBgName = "LaunchImage"
    public let ko_bStartupBgName = "StartupImage.webp"
    
    
    public var ko_isNewUser = false
    // [用户id]
    public var ko_userId: String = (UserDefaults.standard.dictionary(forKey: "user_info")?["userId"] as? String) ?? ""
    public var ko_user: [String: Any]? = UserDefaults.standard.dictionary(forKey: "user_info")
    public var ko_token: String = UserDefaults.standard.string(forKey: "token") ?? ""
    public var ko_encConfig: [String: Any]?
    public var ko_config: [String: Any]?
    public var ko_strategy: [String: Any]?
    public var ko_afConversion: [String : Any]?
    public var ko_afVersion: String?
    public var ko_onAfConversion: (() -> Void)?
    public var ko_onSimpleWebShow: ((_ show: Bool) -> Void)?
    public var ko_uuid: String = KoUserRepository(keychain: KoKeychain()).ko_getDeviceId()
    public var ko_encKey: String = ""
    public var ko_rc_area_code: String = ""
    public var ko_configFbId: String = ""
    public var ko_configFbToken: String = ""
    public var ko_attribution_sdk: String = ""
    public var ko_webIndexUrl: String?
    public var ko_ajData: [String : String]?
    public var ko_ajVersion: String?
    public var ko_inviteCode: String?
    public var ko_forceShowOtherMethod: Bool?
    public var ko_inWeb = false
    public var ko_googleKey = ""
    
    // showInvite 的值是否匹配成功
    // 匹配成功则表示当前是审核模式
    public var ko_showInvite: Bool = false
}

// MARK: - Hexagon ports（由同名存储属性满足，无额外包装方法）

extension KoApp: KoAppShellMutableConfigPort {}
extension KoApp: KoApplicationStateReadingPort {}
extension KoApp: KoLoginInviteAndFlagsPort {}
extension KoApp: KoWebShellSimpleWebAfPort {}
extension KoApp: KoWebSurfaceStatePort {}
