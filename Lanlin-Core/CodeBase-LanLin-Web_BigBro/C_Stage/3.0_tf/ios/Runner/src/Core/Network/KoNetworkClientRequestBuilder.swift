//
//  KoNetworkClientRequestBuilder.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// 网络客户端请求构建辅助类
class KoNetworkClientRequestBuilder {
    weak var networkClient: KoNetworkClient?
    
    init(networkClient: KoNetworkClient) {
        self.networkClient = networkClient
    }
    
    /// 构建HTTP请求头
    func ko_buildHeaders() -> [String: String] {
        var headerMap = ko_createBaseHeaders()
        headerMap = ko_appendDeviceHeaders(to: headerMap)
        headerMap = ko_appendAuthHeaders(to: headerMap)
        headerMap = ko_appendAttributionHeaders(to: headerMap)
        headerMap = ko_appendRiskControlHeaders(to: headerMap)
        
        return headerMap
    }
    
    /// 创建基础请求头
    private func ko_createBaseHeaders() -> [String: String] {
        var result: [String: String] = [:]
        result["is_anchor"] = "false"
        result["platform"] = "iOS"
        result["sec_ver"] = "0"
        return result
    }
    
    /// 追加设备信息请求头
    private func ko_appendDeviceHeaders(to headers: [String: String]) -> [String: String] {
        var updated = headers
        
        let deviceModel = ko_getDeviceIdentifier()
        let langCode = Locale.current.languageCode ?? "en"
        let regionCode = Locale.current.regionCode ?? "en"
        let appVersion = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        
        updated["device-id"] = KoApp.default.ko_uuid
        updated["model"] = deviceModel
        updated["lang"] = langCode
        updated["sys_lan"] = langCode
        updated["device_lang"] = langCode
        updated["device_country"] = regionCode
        updated["ver"] = appVersion
        updated["pkg"] = KoApp.default.ko_pkg
        updated["time_zone"] = TimeZone.current.identifier
        updated["platform_ver"] = UIDevice.current.systemVersion
        updated["system_language"] = Locale.current.identifier
        
        return updated
    }
    
    /// 追加认证信息请求头
    private func ko_appendAuthHeaders(to headers: [String: String]) -> [String: String] {
        var updated = headers
        
        let hasToken = !KoApp.default.ko_token.isEmpty
        if hasToken {
            let bearerToken = String(format: "Bearer %@", KoApp.default.ko_token)
            updated["Authorization"] = bearerToken
            updated["user_id"] = KoApp.default.ko_userId
        }
        
        return updated
    }
    
    /// 追加归因SDK请求头
    private func ko_appendAttributionHeaders(to headers: [String: String]) -> [String: String] {
        var updated = headers
        
        let sdkType = KoApp.default.ko_attribution_sdk
        let isAF = (sdkType == "AF")
        
        if isAF {
            updated["attribution_sdk"] = "AF"
            updated["attribution_sdk_ver"] = KoApp.default.ko_afVersion ?? ""
        } else {
            updated["attribution_sdk"] = "AJ"
            updated["attribution_sdk_ver"] = KoApp.default.ko_ajVersion ?? ""
        }
        
        return updated
    }
    
    /// 追加风控类型请求头
    private func ko_appendRiskControlHeaders(to headers: [String: String]) -> [String: String] {
        var updated = headers
        
        let hasRiskCode = !KoApp.default.ko_rc_area_code.isEmpty
        if hasRiskCode {
            updated["rc_type"] = KoApp.default.ko_rc_area_code
        }
        
        return updated
    }
    
    /// 获取设备标识符
    private func ko_getDeviceIdentifier() -> String {
        var systemInfo = utsname()
        uname(&systemInfo)
        
        let machineCode = withUnsafeBytes(of: &systemInfo.machine) { bytes in
            return String(cString: bytes.bindMemory(to: CChar.self).baseAddress!)
        }
        
        return machineCode
    }
    
    /// 构建风控参数
    func ko_buildRiskParameters() -> [String: Any] {
        let deviceModel = ko_getDeviceIdentifier()
        let parameterPairs = ko_collectRiskParameterPairs(deviceModel: deviceModel)
        
        var resultMap: [String: Any] = [:]
        for pair in parameterPairs {
            resultMap[pair.0] = pair.1
        }
        
        return resultMap
    }
    
    /// 收集风控参数键值对
    private func ko_collectRiskParameterPairs(deviceModel: String) -> [(String, Any)] {
        let appVersion = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        
        var pairs: [(String, Any)] = []
        pairs.append(("platform", "iOS"))
        pairs.append(("pkg", KoApp.default.ko_pkg))
        pairs.append(("ver", appVersion))
        pairs.append(("platform_ver", UIDevice.current.systemVersion))
        pairs.append(("model", deviceModel))
        pairs.append(("user_id", KoApp.default.ko_userId))
        pairs.append(("device_id", KoApp.default.ko_uuid))
        pairs.append(("system_language", Locale.current.identifier))
        pairs.append(("time_zone", TimeZone.current.identifier))
        
        return pairs
    }
}
