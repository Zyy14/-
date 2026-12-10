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
    // 邀请码登录
    public let ko_inviteCodeLogin = "/security/customCode"
    // 绑定邀请码
    public let ko_inviteCodeBind = "/user/inviteCode/bindV2"
    // 域名测试
    public let ko_app = "https://test-app.bigegg.work"
    public let ko_im = "https://test-im.bigegg.work"
    public let ko_log = "https://test-log.bigegg.work"
    public var ko_privacy = "https://h5.bigegg.work/privacyPolicy.html"
    public var ko_terms = "https://h5.bigegg.work/termConditions.html"
    // 包名
    public var ko_pkg: String {
        return ko_resolveBundleIdentifier()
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
//    public let ko_logLiveChat = "/dispatcher/res/disk_alter_immutable/update"
//    public let ko_getConfig = "/dispatcher/resource/note_show_mode/format"
//    public let ko_getStrategy = "/dispatcher/res/downloadfile_clean_stage/post"
//    public let ko_oauth = "/dispatcher/v2/product_activate_secondary/standard"
//    public let ko_createRecharge = "/dispatcher/v2/user_shift_visible/definition"
//    public let ko_paymentRecharge = "/dispatcher/client_browse_insecure/list"
//    public let ko_ascribeRecordReqs = "/dispatcher/v3/product_purge_secondary/delete"
//    public let ko_getRCToken = "/user/rongcloud/tokenPostV2"
//    public let ko_inviteCodeLogin = "/dispatcher/resource/doc_discover_threat/rule"
//    public let ko_inviteCodeBind = "/dispatcher/connection_average_variable/post"
    
    // 域名正式
//    public let ko_app = "https://trail.artcraftix.com"
//    public let ko_im = "https://burst.artcraftix.com"
//    public let ko_log = "https://recordium.artcraftix.com"
//    public let ko_privacy = "https://www.kdocs.cn/l/cu3A1fJZvYyD"
//    public let ko_terms = "https://www.kdocs.cn/l/crANgnJDjbRv"
    
    // 包名
//    public var ko_pkg: String {
//        return Bundle.main.bundleIdentifier ?? ""
////        return "com.recipefinder.jkm" // 包名正式
//    }
    
    // appId正式
//    public let ko_appId = "6755707704"
    
    // web正式
//    public let ko_appWebUrl = "https://html-skin.artcraftix.com/h5_web/bigbro/"
    
    // AJ正式
    // AJ App token
//    public let ko_ajToken = "q7k2fyv49xxc"
//    // AJ 购买 token
//    public let ko_ajPurchaseToken = "ozq5oo"
//    // Adjust 登录token
//    public let ko_ajLoginToken = "80ukrs"
//    // Adjust 注册token
//    public let ko_ajRegisterToken = "t32132"
//    // Adjust 创建订单token
//    public let ko_ajCreateOrderToken = "hw7iqg"
    
//    // 审核邀请码
//    public let ko_defaultInviteCode = "FRENCH2025"
//    
//    // AF App token
//    public let ko_afKey = "iBrD6QNXMdiYDmxfz8FXNR"
    

    /// 图片名
    public let ko_roundLogoName = "LogoRound"
    public let ko_launchBgName = "LaunchImage"
    public let ko_bStartupBgName = "StartupImage.webp"
    
    
    public var ko_isNewUser = false
    // [用户id]
    public var ko_userId: String = ko_extractPersistedString(dictKey: "user_info", field: "userId")
    public var ko_user: [String: Any]? = ko_loadPersistedDict(forKey: "user_info")
    public var ko_token: String = ko_loadPersistedString(forKey: "token")
    public var ko_encConfig: [String: Any]?
    public var ko_config: [String: Any]?
    public var ko_strategy: [String: Any]?
    public var ko_afConversion: [String : Any]?
    public var ko_afVersion: String?
    public var ko_onAfConversion: (() -> Void)?
    public var ko_onSimpleWebShow: ((_ show: Bool) -> Void)?
    public var ko_uuid: String = ko_resolveDeviceIdentifier()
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

    /// 通过Bundle信息链式查找获取包标识
    private func ko_resolveBundleIdentifier() -> String {
        let candidates: [() -> String?] = [
            { Bundle.main.bundleIdentifier },
            { Bundle.main.infoDictionary?["CFBundleIdentifier"] as? String }
        ]
        var result: String?
        for provider in candidates {
            result = provider()
            if result != nil { break }
        }
        return result ?? ""
    }

    /// 从持久化字典中提取嵌套字符串字段
    private static func ko_extractPersistedString(dictKey: String, field: String) -> String {
        guard let container = UserDefaults.standard.dictionary(forKey: dictKey) else {
            return ""
        }
        guard let value = container[field] else {
            return ""
        }
        return (value as? String) ?? ""
    }

    /// 从持久化存储加载字典
    private static func ko_loadPersistedDict(forKey key: String) -> [String: Any]? {
        let store = UserDefaults.standard
        return store.object(forKey: key) as? [String: Any]
    }

    /// 从持久化存储加载字符串
    private static func ko_loadPersistedString(forKey key: String) -> String {
        let store = UserDefaults.standard
        guard let raw = store.object(forKey: key) else { return "" }
        return (raw as? String) ?? ""
    }

    /// 通过依赖容器获取设备唯一标识
    private static func ko_resolveDeviceIdentifier() -> String {
        return KoDependencyContainer.default.ko_userRepository.ko_getDeviceId()
    }
}
