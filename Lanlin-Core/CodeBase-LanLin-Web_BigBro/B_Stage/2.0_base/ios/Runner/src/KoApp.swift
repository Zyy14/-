//
//  KoApp.swift
//  FlutterWebTest
//
//  Created by waibao on 2025/5/30.
//
// 2026.01.16_v3.0base_1刘泽荣

import Foundation
import Security

@objcMembers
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
    // 邀请码登录
    public let ko_inviteCodeLogin = "/security/customCode"
    // 绑定邀请码
    public let ko_inviteCodeBind = "/user/inviteCode/bindV2"
    // 域名测试
    public let ko_app = "https://test-app.bigegg.work"
    public let ko_im = "https://test-im.bigegg.work"
    public let ko_log = "https://test-log.bigegg.work"
    public let ko_privacy = "https://www.kdocs.cn/l/cu3A1fJZvYyD"
    public let ko_terms = "https://www.kdocs.cn/l/crANgnJDjbRv"
    // 包名
    public var ko_pkg: String {
        return Bundle.main.bundleIdentifier ?? ""
//        return "xyz.bigegg.commandos"
    }
    // appID
    public let ko_appId = "6742006733"
    // web测试
    public let ko_appWebUrl = "https://test-h5.bigegg.work/h5_web/bigbro/"
    // AJ测试
    // AJ App token
    public let ko_ajToken = "hewhqhygv8qo"
    // AJ 购买 token
    public let ko_ajPurchaseToken = "feb9rb"
    // Adjust 登录token
    public let ko_ajLoginToken = "gswr9d"
    // Adjust 注册token
    public let ko_ajRegisterToken = "t70glc"
    // Adjust 创建订单token
    public let ko_ajCreateOrderToken = "p1tykf"
    // 审核邀请码
    public let ko_defaultInviteCode = "FRENCH2025"
    // AF App token
    public let ko_afKey = "iBrD6QNXMdiYDmxfz8FXNR"
    
    
    /*********** 正式环境用 **************/
    // 接口路径正式
//    public let ko_logLiveChat = "/dispatcher/res/disk_alter_immutable/update"
//    public let ko_getConfig = "/dispatcher/resource/note_show_mode/format"
//    public let ko_getStrategy = "/dispatcher/res/downloadfile_clean_stage/post"
//    public let ko_oauth = "/dispatcher/v2/product_activate_secondary/standard"
//    public let ko_createRecharge = "/dispatcher/v2/user_shift_visible/definition"
//    public let ko_paymentRecharge = "/dispatcher/client_browse_insecure/list"
//    public let ko_ascribeRecordReqs = "/dispatcher/v3/product_purge_secondary/delete"
//    public let ko_inviteCodeLogin = "/dispatcher/resource/doc_discover_threat/rule"
//    public let ko_inviteCodeBind = "/dispatcher/connection_average_variable/post"
    
    // 域名正式
//    public let ko_app = "https://trail.artcraftix.com"
//    public let ko_im = "https://burst.artcraftix.com"
//    public let ko_log = "https://recordium.artcraftix.com"
    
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
    public var ko_uuid: String = ""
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

    
    fileprivate override init() {
        super.init()
        if let saved = ko_readKeychain(key: "device-id") {
            ko_uuid = saved
        } else {
            let newId = UUID().uuidString
            ko_saveKeychain(key: "device-id", value: newId)
            ko_uuid = newId
        }
    }
    
    /// 清除登录数据
    public func ko_clearLoginData() {
        ko_token = ""
        ko_user = nil
        ko_userId = ""
        UserDefaults.standard.removeObject(forKey: "token")
        UserDefaults.standard.removeObject(forKey: "user_info")
    }
    
    /// 保存数据到钥匙串
    func ko_saveKeychain(key: String, value: String) {
        let data = value.data(using: .utf8)!
        
        // 删除旧的（避免重复）
        let query: [String: Any] = [
            kSecClass as String       : kSecClassGenericPassword,
            kSecAttrAccount as String : key,
            kSecAttrService as String : Bundle.main.bundleIdentifier ?? "default.service"
        ]
        SecItemDelete(query as CFDictionary)
        
        // 添加新的
        var newQuery = query
        newQuery[kSecValueData as String] = data
        SecItemAdd(newQuery as CFDictionary, nil)
    }
    
    /// 从钥匙串读取数据
    func ko_readKeychain(key: String) -> String? {
        let query: [String: Any] = [
            kSecClass as String       : kSecClassGenericPassword,
            kSecAttrAccount as String : key,
            kSecAttrService as String : Bundle.main.bundleIdentifier ?? "default.service",
            kSecReturnData as String  : true,
            kSecMatchLimit as String  : kSecMatchLimitOne
        ]
        
        var result: AnyObject?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        
        if status == errSecSuccess, let data = result as? Data {
            return String(data: data, encoding: .utf8)
        }
        return nil
    }
    
    /// 从钥匙串删除数据
    func ko_deleteKeychain(key: String) {
        let query: [String: Any] = [
            kSecClass as String       : kSecClassGenericPassword,
            kSecAttrAccount as String : key,
            kSecAttrService as String : Bundle.main.bundleIdentifier ?? "default.service"
        ]
        
        SecItemDelete(query as CFDictionary)
    }
}
