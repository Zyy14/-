//
//  KoApp.swift
//  FlutterWebTest
//
//  Created by waibao on 2025/5/30.
//
// 2025.08.19_v5.0_1刘泽荣

import Foundation
import Security

@objcMembers
public class KoApp: NSObject {
    @objc public static let `default` = KoApp()
    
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
     
    public let ko_app = "https://test-app.bigegg.work"
    public let ko_im = "https://test-im.bigegg.work"
    public let ko_log = "https://test-log.bigegg.work"
    
    public let ko_privacy = "https://docs.google.com/document/d/1_ntr-BWJVJGxbH8hlrC-ehD7MvfkXp-zld2ZLYm7MvM/edit?usp=sharing"
    public let ko_terms = "https://docs.google.com/document/d/1Z_R3tNDwFEhtAYbNFlrbSNxNrZiumeWDOvOjc0krnb0/edit?usp=sharing"
    
    // 审核邀请码
    public let ko_defaultInviteCode = "Yuh157"

    // 包名
    public var ko_pkg: String {
        return Bundle.main.bundleIdentifier ?? ""
//        return "xyz.bigegg.commandos"
    }
    // appID
    public let ko_appId = "6753057025"
    // AF App token
    public let ko_afKey = "aSWokaXJjsDFg8M78uaTf8"
    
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
    
    // facebook
    public let ko_fbId = "1845819199395462"
    public let ko_fbToken = "f602243edf649b258c51a295a344f642"

    /// 图片名
    public let ko_roundLogoName = "LogoRound"
    public let ko_launchBgName = "LaunchImage"
    public let ko_loginNextName = "LoginNext"
    public let ko_loginBackName = "LoginBack"
    public let ko_loginFastName = "LoginFast"
    public let ko_bStartupBgName = "StartupImage.webp"
    
    public let ko_appWebUrl = "https://test-h5.bigegg.work/h5_web/bigbro/"
    
    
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
    @discardableResult
    func ko_saveKeychain(key: String, value: String) -> Bool {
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
        return SecItemAdd(newQuery as CFDictionary, nil) == errSecSuccess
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
}
