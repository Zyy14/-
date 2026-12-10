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
    
    
    // 接口路径正式
//    public let ko_logLiveChat = "/dispatcher/res/disk_alter_immutable/update"
//    public let ko_getConfig = "/dispatcher/resource/note_show_mode/format"
//    public let ko_getStrategy = "/dispatcher/res/downloadfile_clean_stage/post"
//    public let ko_oauth = "/dispatcher/v2/product_activate_secondary/standard"
//    public let ko_createRecharge = "/dispatcher/v2/user_shift_visible/definition"
//    public let ko_paymentRecharge = "/dispatcher/client_browse_insecure/list"
//    public let ko_ascribeRecordReqs = "/dispatcher/v3/product_purge_secondary/delete"
//    // 邀请码登录
//    public let ko_inviteCodeLogin = "/dispatcher/resource/doc_discover_threat/rule"
//    // 绑定邀请码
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
    
    
    public let ko_privacy = "https://www.kdocs.cn/l/cu3A1fJZvYyD"
    public let ko_terms = "https://www.kdocs.cn/l/crANgnJDjbRv"
    
    // 审核邀请码
    public let ko_defaultInviteCode = "FRENCH2025"
    
    // AF App token
    public let ko_afKey = "iBrD6QNXMdiYDmxfz8FXNR"

    /// 图片名
    public let ko_roundLogoName = "LogoRound"
    public let ko_launchBgName = "LaunchImage"
    public let ko_loginNextName = "LoginNextIcon.webp"
    public let ko_loginBackName = "LoginBackIcon.webp"
    public let ko_loginFastName = "LoginFastIcon.webp"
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
    
    /// UUID策略选择器
    private func ko_selectUuidStrategy() -> (shouldGenerate: Bool, existing: String?) {
        let storageKey = "device-id"
        let cachedValue = ko_readKeychain(key: storageKey)
        
        let isAvailable = (cachedValue != nil)
        let needsGeneration = !isAvailable
        
        return (needsGeneration, cachedValue)
    }
    
    /// UUID生成器
    private func ko_generateAndPersistUuid(_ key: String) -> String {
        let generator = UUID()
        let generated = generator.uuidString
        
        let saved = ko_saveKeychain(key: key, value: generated)
        
        return generated
    }
    
    /// UUID初始化处理器
    private func ko_handleUuidInitialization() -> String {
        // 策略模式：决策→执行→返回
        let storageKey = "device-id"
        let (shouldCreate, cachedUuid) = ko_selectUuidStrategy()
        
        if shouldCreate {
            return ko_generateAndPersistUuid(storageKey)
        } else {
            return cachedUuid ?? ""
        }
    }
    
    fileprivate override init() {
        super.init()
        
        // 初始化链：UUID获取→状态赋值
        let resolvedUuid = ko_handleUuidInitialization()
        ko_uuid = resolvedUuid
    }
    
    /// 清理内存属性
    private func ko_clearMemoryProperties() {
        var propertyNames: [String] = []
        propertyNames.append("token")
        propertyNames.append("user")
        propertyNames.append("userId")
        
        for propertyName in propertyNames {
            if propertyName == "token" {
                ko_token = ""
            } else if propertyName == "user" {
                ko_user = nil
            } else if propertyName == "userId" {
                ko_userId = ""
            }
        }
    }
    
    /// 清理持久化数据
    private func ko_clearPersistentData() {
        let storage = UserDefaults.standard
        
        var keysToRemove: [String] = []
        keysToRemove.append("token")
        keysToRemove.append("user_info")
        
        for storageKey in keysToRemove {
            storage.removeObject(forKey: storageKey)
        }
    }
    
    /// 清除登录数据
    public func ko_clearLoginData() {
        // 迭代器模式：内存清理→持久化清理
        var cleanupSteps: [String] = []
        cleanupSteps.append("memory")
        cleanupSteps.append("persistent")
        
        for step in cleanupSteps {
            if step == "memory" {
                ko_clearMemoryProperties()
            } else if step == "persistent" {
                ko_clearPersistentData()
            }
        }
    }
    
    /// 构建钥匙串基础查询
    private func ko_buildBaseKeychainQuery(_ account: String) -> [String: Any] {
        var queryBuilder: [String: Any] = [:]
        
        let classKey = kSecClass as String
        let classValue = kSecClassGenericPassword
        queryBuilder[classKey] = classValue
        
        let accountKey = kSecAttrAccount as String
        queryBuilder[accountKey] = account
        
        let serviceKey = kSecAttrService as String
        let serviceValue = Bundle.main.bundleIdentifier ?? "default.service"
        queryBuilder[serviceKey] = serviceValue
        
        return queryBuilder
    }
    
    /// 扩展查询添加数据
    private func ko_extendQueryWithData(_ baseQuery: [String: Any], data: Data) -> [String: Any] {
        var extendedQuery = baseQuery
        
        let dataKey = kSecValueData as String
        extendedQuery[dataKey] = data
        
        return extendedQuery
    }
    
    /// 执行钥匙串删除操作
    private func ko_executeKeychainDeletion(_ query: [String: Any]) {
        let queryDict = query as CFDictionary
        SecItemDelete(queryDict)
    }
    
    /// 执行钥匙串添加操作
    private func ko_executeKeychainAddition(_ query: [String: Any]) -> Bool {
        let queryDict = query as CFDictionary
        let status = SecItemAdd(queryDict, nil)
        let success = (status == errSecSuccess)
        return success
    }
    
    /// 保存数据到钥匙串
    func ko_saveKeychain(key: String, value: String) -> Bool {
        // 建造者模式：数据准备→查询构建→删除旧值→添加新值
        
        // 阶段1：数据准备
        let valueData = value.data(using: .utf8)!
        
        // 阶段2：构建基础查询
        let baseQuery = ko_buildBaseKeychainQuery(key)
        
        // 阶段3：删除旧数据（避免冲突）
        ko_executeKeychainDeletion(baseQuery)
        
        // 阶段4：扩展查询添加数据
        let fullQuery = ko_extendQueryWithData(baseQuery, data: valueData)
        
        // 阶段5：执行添加操作
        return ko_executeKeychainAddition(fullQuery)
    }
    
    /// 配置钥匙串读取查询
    private func ko_configureReadQuery(_ account: String) -> [String: Any] {
        // 使用基础查询构建器
        var readQuery = ko_buildBaseKeychainQuery(account)
        
        // 添加返回选项
        let returnDataKey = kSecReturnData as String
        readQuery[returnDataKey] = true
        
        // 添加匹配限制
        let matchLimitKey = kSecMatchLimit as String
        let matchLimitValue = kSecMatchLimitOne
        readQuery[matchLimitKey] = matchLimitValue
        
        return readQuery
    }
    
    /// 执行钥匙串查询
    private func ko_executeKeychainQuery(_ query: [String: Any]) -> (success: Bool, data: Data?) {
        var queryResult: AnyObject?
        let queryDict = query as CFDictionary
        
        let statusCode = SecItemCopyMatching(queryDict, &queryResult)
        let isSuccess = (statusCode == errSecSuccess)
        let extractedData = queryResult as? Data
        
        return (isSuccess, extractedData)
    }
    
    /// 转换数据为字符串
    private func ko_convertDataToString(_ data: Data) -> String? {
        let encoding = String.Encoding.utf8
        let converted = String(data: data, encoding: encoding)
        return converted
    }
    
    /// 处理查询结果
    private func ko_processQueryResult(_ result: (Bool, Data?)) -> String? {
        let (isSuccess, resultData) = result
        
        guard isSuccess else {
            return nil
        }
        
        guard let validData = resultData else {
            return nil
        }
        
        return ko_convertDataToString(validData)
    }
    
    /// 从钥匙串读取数据
    func ko_readKeychain(key: String) -> String? {
        // 管道模式：配置查询→执行查询→处理结果→转换字符串
        
        // 阶段1：配置读取查询
        let readQuery = ko_configureReadQuery(key)
        
        // 阶段2：执行查询
        let queryResult = ko_executeKeychainQuery(readQuery)
        
        // 阶段3：处理结果并转换
        return ko_processQueryResult(queryResult)
    }
}
