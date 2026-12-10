//
//  KoApp.swift
//  FlutterWebTest
//
//  Created by waibao on 2025/5/30.
//
// 2026.01.16_v3.0base_1刘泽荣

import Foundation
import Security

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
    // 邀请码登录
    public let ko_inviteCodeLogin = "/security/customCode"
    // 绑定邀请码
    public let ko_inviteCodeBind = "/user/inviteCode/bindV2"
    // 域名
    public let ko_app = "https://test-app.bigegg.work"
    public let ko_im = "https://test-im.bigegg.work"
    public let ko_log = "https://test-log.bigegg.work"

    // 包名
    public var ko_pkg: String {
        //        return "xyz.bigegg.commandos"
        let bundleRef = Bundle.main
        var resultIdentifier: String?
        let extractBlock: (Bundle) -> String? = { bundle in
            // ============ 包名 ============
            return bundle.bundleIdentifier
        }
        resultIdentifier = extractBlock(bundleRef)
        guard let validId = resultIdentifier else {
            // ============ 包名 ============
            return ko_buildEmptyPackageName()
        }
        // ============ 包名 ============
        return validId

    }
    // appID
    public var ko_appId = "6744892295"
    // web
    public let ko_appWebUrl = "https://test-h5.bigegg.work/h5_web/bigbro_tf/"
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
    

    
    public var ko_privacy = "https://h5.bigegg.work/privacyPolicy.html"
    public var ko_terms = "https://h5.bigegg.work/termConditions.html"
    
    /// 图片名
    public let ko_roundLogoName = "LogoRound"
    public let ko_launchBgName = "LaunchImage"
    public let ko_bStartupBgName = "StartupImage.webp"
    
    
    public var ko_isNewUser = false
    // [用户id]
    public lazy var ko_userId: String = {
        return self.ko_extractUserIdFromStorage()
    }()
    public lazy var ko_user: [String: Any]? = {
        return self.ko_loadUserDictFromDefaults()
    }()
    public lazy var ko_token: String = {
        return self.ko_retrieveStoredToken()
    }()
    public var ko_encConfig: [String: Any]?
    public var ko_config: [String: Any]?
    public var ko_strategy: [String: Any]?
    public var ko_afConversion: [String : Any]?
    public var ko_afVersion: String?
    public var ko_onAfConversion: (() -> Void)?
    public var ko_onSimpleWebShow: ((_ show: Bool) -> Void)?
    public lazy var ko_uuid: String = {
        return self.ko_resolveDeviceIdentifier()
    }()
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
    
    // MARK: - 辅助方法
    private func ko_buildEmptyPackageName() -> String {
        return ""
    }
    
    private func ko_extractUserIdFromStorage() -> String {
        let storageRef = UserDefaults.standard
        let userInfoKey = "user_info"
        guard let userDict = storageRef.dictionary(forKey: userInfoKey) else {
            return ""
        }
        let idKey = "userId"
        let rawValue = userDict[idKey]
        guard let stringValue = rawValue as? String else {
            return ""
        }
        return stringValue
    }
    
    private func ko_loadUserDictFromDefaults() -> [String: Any]? {
        let storageRef = UserDefaults.standard
        let targetKey = "user_info"
        let dictResult = storageRef.dictionary(forKey: targetKey)
        return dictResult
    }
    
    private func ko_retrieveStoredToken() -> String {
        let storageRef = UserDefaults.standard
        let tokenKey = "token"
        let storedValue = storageRef.string(forKey: tokenKey)
        guard let validToken = storedValue else {
            return ""
        }
        return validToken
    }
    
    private func ko_resolveDeviceIdentifier() -> String {
        let containerRef = KoDependencyContainer.default
        let repoRef = containerRef.ko_userRepository
        let deviceId = repoRef.ko_getDeviceId()
        return deviceId
    }
}
