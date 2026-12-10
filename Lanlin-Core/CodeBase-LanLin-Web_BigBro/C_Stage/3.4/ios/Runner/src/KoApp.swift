//
//  KoApp.swift
//  FlutterWebTest
//
//  Created by waibao on 2025/5/30.
//
// 2026.03.17_v3.4_1刘泽荣

import Foundation
import Security

public class KoApp: NSObject {
    /// 单例实例
    @objc public static let `default` = KoApp()
    
    // ========== 测试环境：整块注释掉并取消下面正式环境块注释则切换为正式 ==========
    /// 日志接口
    public let ko_logLiveChat = "/log/liveChatPostV2"
    /// 获取应用配置接口路径
    public let ko_getConfig = "/config/getAppConfigPostV2"
    /// 获取策略接口路径
    public let ko_getStrategy = "/config/getStrategyPostV2"
    /// 登录接口
    public let ko_oauth = "/security/oauth"
    /// 创建充值接口路径
    public let ko_createRecharge = "/coin/recharge/create"
    /// 支付充值接口路径
    public let ko_paymentRecharge = "/coin/recharge/payment/ipa"
    /// 归因记录接口路径
    public let ko_ascribeRecordReqs = "/hit/ascribeRecordReqs"
    /// 融云 Token 接口路径
    public let ko_getRCToken = "/user/rongcloud/tokenPostV2"
    /// 邀请码登录接口路径
    public let ko_inviteCodeLogin = "/security/customCode"
    /// 绑定邀请码接口路径
    public let ko_inviteCodeBind = "/user/inviteCode/bindV2"
    /// 应用主域名
    public let ko_app = "https://test-app.bigegg.work"
    /// IM 域名
    public let ko_im = "https://test-im.bigegg.work"
    /// 日志域名
    public let ko_log = "https://test-log.bigegg.work"
    /// 隐私政策页 URL
    public var ko_privacy = "https://h5.bigegg.work/privacyPolicy.html"
    /// 服务条款页 URL
    public var ko_terms = "https://h5.bigegg.work/termConditions.html"
    /// 包名（从 Bundle 读取，下方注释可覆盖）
    public var ko_pkg: String {
        return Bundle.main.bundleIdentifier ?? ""
//        return "xyz.bigegg.commandos"
    }
    /// 应用 ID
    public var ko_appId = "6744892295"
    /// Web 基础 URL
    public let ko_appWebUrl = "https://test-h5.bigegg.work/h5_web/bigbro/"
    /// Adjust 应用 Token
    public var ko_ajToken = "hewhqhygv8qo"
    /// Adjust 购买事件 Token
    public var ko_ajPurchaseToken = "feb9rb"
    /// Adjust 登录事件 Token
    public var ko_ajLoginToken = "gswr9d"
    /// Adjust 注册事件 Token
    public var ko_ajRegisterToken = "t70glc"
    /// Adjust 创建订单事件 Token
    public var ko_ajCreateOrderToken = "p1tykf"
    /// 审核用默认邀请码
    public let ko_defaultInviteCode = "FRENCH2025"
    /// AppsFlyer 开发密钥
    public var ko_afKey = "CdDZvp4YUUuK885HKLoezU"
    // ========== 测试环境结束 ==========
    
    
    
    
    // ========== 正式环境：整块取消注释则使用正式配置（同时需注释掉上面测试环境块）==========
    /*
    /// 日志接口
    public let ko_logLiveChat = "/log/liveChatPostV2"
    /// 获取应用配置接口路径
    public let ko_getConfig = "/config/getAppConfigPostV2"
    /// 获取策略接口路径
    public let ko_getStrategy = "/config/getStrategyPostV2"
    /// 登录接口
    public let ko_oauth = "/security/oauth"
    /// 创建充值接口路径
    public let ko_createRecharge = "/coin/recharge/create"
    /// 支付充值接口路径
    public let ko_paymentRecharge = "/coin/recharge/payment/ipa"
    /// 归因记录接口路径
    public let ko_ascribeRecordReqs = "/hit/ascribeRecordReqs"
    /// 融云 Token 接口路径
    public let ko_getRCToken = "/user/rongcloud/tokenPostV2"
    /// 邀请码登录接口路径
    public let ko_inviteCodeLogin = "/security/customCode"
    /// 绑定邀请码接口路径
    public let ko_inviteCodeBind = "/user/inviteCode/bindV2"
    
    /// 应用主域名
    public let ko_app = "https://test-app.bigegg.work"
    /// IM 域名
    public let ko_im = "https://test-im.bigegg.work"
    /// 日志域名
    public let ko_log = "https://test-log.bigegg.work"
    /// 隐私政策页 URL
    public let ko_privacy = "https://h5.bigegg.work/privacyPolicy.html"
    /// 服务条款页 URL
    public let ko_terms = "https://h5.bigegg.work/termConditions.html"
    
    /// 包名
    public var ko_pkg: String {
        return Bundle.main.bundleIdentifier ?? ""
//        return "xyz.bigegg.commandos" // 包名正式
    }
    
    /// 应用 ID
    public let ko_appId = ""
    
    /// Web URL
    public let ko_appWebUrl = "https://test-h5.bigegg.work/h5_web/bigbro/"
    
    /// Adjust 应用 Token
    public let ko_ajToken = ""
    /// Adjust 购买事件 Token
    public let ko_ajPurchaseToken = ""
    /// Adjust 登录事件 Token
    public let ko_ajLoginToken = ""
    /// Adjust 注册事件 Token
    public let ko_ajRegisterToken = ""
    /// Adjust 创建订单事件 Token
    public let ko_ajCreateOrderToken = ""
    
    /// 审核用默认邀请码
    public let ko_defaultInviteCode = "FRENCH2025"
    /// AppsFlyer 开发密钥
    public let ko_afKey = ""
    */
    // ========== 正式环境结束 ==========

    
    

    /// 圆形 Logo 图片资源名
    public let ko_roundLogoName = "LogoRound"
    /// 启动页背景图资源名
    public let ko_launchBgName = "LaunchImage"
    /// 荷尔蒙图名称
    public let ko_bStartupBgName = "StartupImage.webp"
    
    
    /// 是否为新用户（首次注册）
    public var ko_isNewUser = false
    /// 当前用户 ID（存于 user_info）
    public var ko_userId: String = (UserDefaults.standard.dictionary(forKey: "user_info")?["userId"] as? String) ?? ""
    /// 当前用户信息字典（持久化）
    public var ko_user: [String: Any]? = UserDefaults.standard.dictionary(forKey: "user_info")
    /// 登录 Token（持久化）
    public var ko_token: String = UserDefaults.standard.string(forKey: "token") ?? ""
    /// 服务端下发的加密配置
    public var ko_encConfig: [String: Any]?
    /// 解密后的应用配置
    public var ko_config: [String: Any]?
    /// 服务端下发的策略数据
    public var ko_strategy: [String: Any]?
    /// AppsFlyer 转化数据
    public var ko_afConversion: [String : Any]?
    /// AppsFlyer SDK 版本字符串
    public var ko_afVersion: String?
    /// AppsFlyer 转化就绪时的回调
    public var ko_onAfConversion: (() -> Void)?
    /// 控制简易 Web（如邀请码）显示/隐藏的回调
    public var ko_onSimpleWebShow: ((_ show: Bool) -> Void)?
    /// 设备 UUID
    public var ko_uuid: String = KoDependencyContainer.default.ko_userRepository.ko_getDeviceId()
    /// 接口 AES 加密密钥
    public var ko_encKey: String = ""
    /// 融云区号
    public var ko_rc_area_code: String = ""
    /// 配置中的 Facebook App ID
    public var ko_configFbId: String = ""
    /// 配置中的 Facebook Token
    public var ko_configFbToken: String = ""
    /// 归因 SDK 名称（如 AF / AJ）
    public var ko_attribution_sdk: String = ""
    /// Web 首页 URL（可选）
    public var ko_webIndexUrl: String?
    /// Adjust 归因数据
    public var ko_ajData: [String : String]?
    /// Adjust SDK 版本字符串
    public var ko_ajVersion: String?
    /// 当前邀请码（可选）
    public var ko_inviteCode: String?
    /// 是否强制展示其他登录方式
    public var ko_forceShowOtherMethod: Bool?
    /// 是否处于 Web 流程中
    public var ko_inWeb = false
    /// Google API 密钥
    public var ko_googleKey = ""
    
    /// 是否展示邀请码；为 true 且匹配逻辑满足时表示审核模式
    public var ko_showInvite: Bool = false
}
