//
//  KoApp.swift
//  FlutterWebTest
//
//  Created by waibao on 2025/5/30.
//
// 2026.04.01_v4.0base_1刘泽荣

import Foundation
import Security

/// 持久化用户会话快照，作为初始化阶段的只读数据源
private struct KoSessionSnapshot {
    let userInfo: [String: Any]?
    let token: String

    /// 从 UserDefaults 加载用户会话数据
    static func ko_load() -> KoSessionSnapshot {
        let defaults = UserDefaults.standard
        let info = defaults.dictionary(forKey: "user_info")
        let tok = defaults.string(forKey: "token") ?? ""
        return KoSessionSnapshot(userInfo: info, token: tok)
    }

    /// 从 userInfo 字典中提取 userId
    func ko_resolveUserId() -> String {
        guard let dict = userInfo, let uid = dict["userId"] as? String else { return "" }
        return uid
    }
}

public class KoApp: NSObject {
    @objc public static let `default` = KoApp()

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
    // web
    public let ko_appWebUrl = "https://test-h5.bigegg.work/h5_web/bigbro/"
    
    public var ko_privacy = "https://h5.bigegg.work/privacyPolicy.html"
    public var ko_terms = "https://h5.bigegg.work/termConditions.html"
    // 包名
    public var ko_pkg: String {
        // ============ 包名 ============
        return Bundle.main.bundleIdentifier ?? ""
//        return "xyz.bigegg.commandos"
    }
    // appID
    public var ko_appId = "6744892295"

    // AJ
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
    public var ko_userId: String
    public var ko_user: [String: Any]?
    public var ko_token: String
    public var ko_encConfig: [String: Any]?
    public var ko_config: [String: Any]?
    public var ko_strategy: [String: Any]?
    public var ko_afConversion: [String : Any]?
    public var ko_afVersion: String?
    public var ko_onAfConversion: (() -> Void)?
    public var ko_onSimpleWebShow: ((_ show: Bool) -> Void)?
    public var ko_uuid: String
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

    
    override init() {
        let snapshot = KoSessionSnapshot.ko_load()
        ko_user = snapshot.userInfo
        ko_userId = snapshot.ko_resolveUserId()
        ko_token = snapshot.token
        ko_uuid = KoUserRepository(keychain: KoKeychain()).ko_getDeviceId()
        super.init()
    }
}

// MARK: - Hexagon ports（由同名存储属性满足，无额外包装方法）

extension KoApp: KoAppShellMutableConfigPort {}
extension KoApp: KoApplicationStateReadingPort {}
extension KoApp: KoLoginInviteAndFlagsPort {}
extension KoApp: KoWebShellSimpleWebAfPort {}
extension KoApp: KoWebSurfaceStatePort {}
