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
     
    public let ko_app = "https://test-app.bigegg.work"
    public let ko_im = "https://test-im.bigegg.work"
    public let ko_log = "https://test-log.bigegg.work"
    
    public let ko_privacy = "https://h5.bigegg.work/privacyPolicy.html"
    public let ko_terms = "https://h5.bigegg.work/termConditions.html"

    // 包名
    public var ko_pkg: String {
        return Bundle.main.bundleIdentifier ?? ""
//        return "xyz.bigegg.commandos"
    }
    // appID
    public let ko_appId = "6742006733"
    // AF App token
    public let ko_afKey = "iBrD6QNXMdiYDmxfz8FXNR"
    /// App举报页面的应用副标题
    public let ko_reportSubheading = " - Live Video Chat"
    /// App举报页面的应用说明
    public let ko_reportDescription = "Cam Meet&Call With Girls"
    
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

    /// 图片名
    public let ko_roundLogoName = "logo_round"
    public let ko_launchBgName = "LaunchImage"
    public let ko_bStartupBgName = "StartupImage.webp"
    
    public let ko_appWebUrl = "https://test-h5.bigegg.work/h5_web/big_bro/"
    
    
    public var ko_isNewUser = false
    // [用户id]
    public var ko_userId: String = (UserDefaults.standard.dictionary(forKey: "ko_user_info")?["userId"] as? String) ?? ""
    public var ko_user: [String: Any]? = UserDefaults.standard.dictionary(forKey: "ko_user_info")
    public var ko_token: String = UserDefaults.standard.string(forKey: "ko_token") ?? ""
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
    /// 功能：清除内存和持久化存储中的用户登录信息
    /// 重构检查重点：数据清理的完整性，是否需要清理更多相关数据
    public func ko_clearLoginData() {
        ko_token = ""
        UserDefaults.standard.removeObject(forKey: "ko_token")
        UserDefaults.standard.removeObject(forKey: "ko_user_info")
    }
    
    /// 保存数据到钥匙串
    /// 功能：将字符串数据安全存储到系统钥匙串中
    /// 重构检查重点：错误处理，安全性配置，重复数据处理
    @discardableResult
    fileprivate func ko_saveKeychain(key: String, value: String) -> Bool {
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
    /// 功能：从系统钥匙串中安全读取存储的字符串数据
    /// 重构检查重点：错误处理，数据解码安全性，返回值的合理性
    fileprivate func ko_readKeychain(key: String) -> String? {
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
