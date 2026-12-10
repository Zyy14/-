//
//  KoAnalyticsManagerAttributionHandler.swift
//  Swift-Web
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import AppsFlyerLib
import Adjust

/// 分析管理器归因处理辅助类
class KoAnalyticsManagerAttributionHandler {
    weak var analyticsManager: KoAnalyticsManager?
    
    init(analyticsManager: KoAnalyticsManager) {
        self.analyticsManager = analyticsManager
    }
    
    /// 处理AppsFlyer归因数据并上报
    func ko_afHitAscribeRecordy(_ data: [String : Any]?) {
        guard let manager = analyticsManager else { return }
        
        [data].compactMap { $0 }.forEach { dic in
            [(try? JSONSerialization.data(withJSONObject: dic, options: []))].compactMap { $0 }.forEach {
                UserDefaults.standard.set($0, forKey: "af_data")
            }
        }

        guard [KoApp.default.ko_attribution_sdk].contains("AF") else { return }
        
        let finalData: [String: Any]? = [data].first ?? {
            if let stored = UserDefaults.standard.data(forKey: "af_data"),
               let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] {
                KoApp.default.ko_afConversion = dic
                return dic
            }
            return nil
        }()
        
        var baseParams: [(String, Any)] = []
        baseParams.append(("attributionSdk", "AF" as Any))
        baseParams.append(("attributionSdkVer", AppsFlyerLib.shared().getSDKVersion() as Any))
        baseParams.append(("pkg", KoApp.default.ko_pkg as Any))
        baseParams.append(("ver", Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "" as Any))
        baseParams.append(("device-id", KoApp.default.ko_uuid as Any))
        baseParams.append(("userId", KoApp.default.ko_userId as Any))
        
        var dataParamKeys: [(String, String)] = []
        dataParamKeys.append(("utmSource", "utm_source"))
        dataParamKeys.append(("adgroupId", "adgroup_id"))
        dataParamKeys.append(("afStatus", "af_status"))
        dataParamKeys.append(("agency", "agency"))
        dataParamKeys.append(("campaign", "campaign"))
        dataParamKeys.append(("campaignId", "campaign_id"))
        dataParamKeys.append(("adset", "adset"))
        dataParamKeys.append(("adsetId", "adset_id"))
        dataParamKeys.append(("afChannel", "af_channel"))
        let dataParams = dataParamKeys.map { key, dataKey in (key, finalData?[dataKey] ?? "" as Any) }
        
        let parameters = (baseParams + dataParams).reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
        
        [manager.ko_networkClient].forEach { $0.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in }) }
    }
    
    /// 处理Adjust归因数据并上报
    func ko_ajHitAscribeRecordy(_ data: ADJAttribution?) {
        guard let manager = analyticsManager else { return }
        
        [data?.dictionary() as? [String: Any]].compactMap { $0 }.forEach { dic in
            [(try? JSONSerialization.data(withJSONObject: dic, options: []))].compactMap { $0 }.forEach { jsonData in
                [UserDefaults.standard].forEach { $0.set(jsonData, forKey: "aj_data") }
            }
        }

        guard ![KoApp.default.ko_attribution_sdk].contains("AF") else { return }
        
        let finalData: ADJAttribution? = [data].first ?? {
            if let stored = UserDefaults.standard.data(forKey: "aj_data"),
               let dic = try? JSONSerialization.jsonObject(with: stored, options: []) as? [String: Any] {
                let adid = dic["adid"] as? String ?? ""
                let attr = ADJAttribution.data(withJsonDict: dic, adid: adid)
                if let attr = attr {
                    var mapFields: [(String, String?)] = []
                    mapFields.append(("network", attr.network))
                    mapFields.append(("adgroup", attr.adgroup))
                    mapFields.append(("creative", attr.creative))
                    mapFields.append(("campaign", attr.campaign))
                    let map = mapFields.reduce(into: [String: String]()) { $0[$1.0] = manager.ko_urlEncoded($1.1 ?? "") }
                    [KoApp.default].forEach { $0.ko_ajData = map }
                }
                return attr
            }
            return nil
        }()
        
        var baseParams: [(String, Any)] = []
        baseParams.append(("pkg", KoApp.default.ko_pkg as Any))
        baseParams.append(("ver", Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "" as Any))
        baseParams.append(("device-id", KoApp.default.ko_uuid as Any))
        baseParams.append(("userId", KoApp.default.ko_userId as Any))
        baseParams.append(("attributionSdk", KoApp.default.ko_attribution_sdk as Any))
        baseParams.append(("attributionSdkVer", Adjust.sdkVersion() ?? "" as Any))
        
        var attrFields: [(String, String?)] = []
        attrFields.append(("utmSource", finalData?.network))
        attrFields.append(("adgroupId", finalData?.adgroup))
        attrFields.append(("adsetId", finalData?.creative))
        attrFields.append(("campaignId", finalData?.campaign))
        let attrParams = attrFields.map { key, value in (key, manager.ko_urlEncoded(value ?? "") as Any) }
        
        var emptyKeys: [String] = []
        emptyKeys.append("adset")
        emptyKeys.append("afStatus")
        emptyKeys.append("agency")
        emptyKeys.append("afChannel")
        emptyKeys.append("campaign")
        let emptyParams = emptyKeys.map { ($0, "" as Any) }
        
        let parameters = (baseParams + attrParams + emptyParams).reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
        
        [manager.ko_networkClient].forEach { $0.ko_post(url: KoApp.default.ko_ascribeRecordReqs, parameters: parameters, completion: { _ in }) }
    }
}
