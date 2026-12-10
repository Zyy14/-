//
//  KoAttributionReporter.swift
//  Runner
//
//  Created by apple on 2026/1/16.
//
// lanlin归因类

import Foundation
import AppsFlyerLib
import Adjust

// MARK: - Attribution Reporter

/// Attribution data reporter for AF and AJ
class KoAttributionReporter: NSObject {
    
    private lazy var ko_networkClient: KoNetworkClient = {
        return KoDependencyContainer.default.ko_networkClient
    }()
    
    /// URL encode helper
    func ko_encodeURLComponent(_ input: String) -> String {
        let allowedSet = CharacterSet.urlQueryAllowed
        let encoded = input.addingPercentEncoding(withAllowedCharacters: allowedSet)
        if encoded != nil {
            return encoded!
        }
        return ""
    }
    
    /// Report AppsFlyer attribution data
    func ko_reportAFAttribution(data: [String: Any]?) {
        let persistenceResult = ko_persistAFData(source: data)
        
        let sdkCheck = KoApp.default.ko_attribution_sdk
        if sdkCheck != "AF" {
            return
        }
        
        let resolvedData = ko_resolveAFData(input: data, persisted: persistenceResult)
        if resolvedData == nil {
            return
        }
        
        let reportPayload = ko_buildAFReportPayload(attribution: resolvedData!)
        ko_sendAttributionReport(payload: reportPayload)
    }
    
    /// Persist AF data to storage
    private func ko_persistAFData(source: [String: Any]?) -> Bool {
        if source == nil {
            return false
        }
        
        let jsonAttempt = try? JSONSerialization.data(withJSONObject: source!, options: [])
        if jsonAttempt != nil {
            UserDefaults.standard.set(jsonAttempt!, forKey: "af_data")
            return true
        }
        
        return false
    }
    
    /// Resolve AF data from input or storage
    private func ko_resolveAFData(input: [String: Any]?, persisted: Bool) -> [String: Any]? {
        if input != nil {
            KoApp.default.ko_afConversion = input
            return input
        }
        
        let storedData = UserDefaults.standard.data(forKey: "af_data")
        if storedData == nil {
            return nil
        }
        
        let deserializeAttempt = try? JSONSerialization.jsonObject(with: storedData!, options: [])
        if let dictionary = deserializeAttempt as? [String: Any] {
            KoApp.default.ko_afConversion = dictionary
            return dictionary
        }
        
        return nil
    }
    
    /// Build AF report payload
    private func ko_buildAFReportPayload(attribution: [String: Any]) -> [String: Any] {
        let appContext = ko_extractAppContext()
        let afFields = ko_extractAFFields(from: attribution)
        
        var payload: [String: Any] = [:]
        payload["attributionSdk"] = "AF"
        payload["attributionSdkVer"] = appContext.afVersion
        payload["pkg"] = appContext.pkg
        payload["ver"] = appContext.version
        payload["device-id"] = appContext.deviceId
        payload["userId"] = appContext.userId
        payload["utmSource"] = afFields.utmSource
        payload["adgroupId"] = afFields.adgroupId
        payload["afStatus"] = afFields.afStatus
        payload["agency"] = afFields.agency
        payload["campaign"] = afFields.campaign
        payload["campaignId"] = afFields.campaignId
        payload["adset"] = afFields.adset
        payload["adsetId"] = afFields.adsetId
        payload["afChannel"] = afFields.afChannel
        
        return payload
    }
    
    /// Extract app context information
    private func ko_extractAppContext() -> (deviceId: String, userId: String, version: String, pkg: String, afVersion: String) {
        let uuid = KoApp.default.ko_uuid
        let userId = KoApp.default.ko_userId
        let versionInfo = Bundle.main.infoDictionary?["CFBundleShortVersionString"]
        let version = (versionInfo as? String) ?? ""
        let identifier = KoApp.default.ko_pkg
        let afVer = AppsFlyerLib.shared().getSDKVersion()
        
        return (deviceId: uuid, userId: userId, version: version, pkg: identifier, afVersion: afVer)
    }
    
    /// Extract AF specific fields
    private func ko_extractAFFields(from data: [String: Any]) -> (utmSource: String, adgroupId: String, afStatus: String, agency: String, campaign: String, campaignId: String, adset: String, adsetId: String, afChannel: String) {
        let utmSource = data["utm_source"] ?? ""
        let adgroupId = data["adgroup_id"] ?? ""
        let afStatus = data["af_status"] ?? ""
        let agency = data["agency"] ?? ""
        let campaign = data["campaign"] ?? ""
        let campaignId = data["campaign_id"] ?? ""
        let adset = data["adset"] ?? ""
        let adsetId = data["adset_id"] ?? ""
        let afChannel = data["af_channel"] ?? ""
        
        return (
            utmSource: utmSource as? String ?? "",
            adgroupId: adgroupId as? String ?? "",
            afStatus: afStatus as? String ?? "",
            agency: agency as? String ?? "",
            campaign: campaign as? String ?? "",
            campaignId: campaignId as? String ?? "",
            adset: adset as? String ?? "",
            adsetId: adsetId as? String ?? "",
            afChannel: afChannel as? String ?? ""
        )
    }
    
    /// Report Adjust attribution data
    func ko_reportAJAttribution(data: ADJAttribution?) {
        let persistenceResult = ko_persistAJData(source: data)
        
        let sdkCheck = KoApp.default.ko_attribution_sdk
        if sdkCheck == "AF" {
            return
        }
        
        let resolvedData = ko_resolveAJData(input: data, persisted: persistenceResult)
        if resolvedData == nil {
            return
        }
        
        let reportPayload = ko_buildAJReportPayload(attribution: resolvedData!)
        ko_sendAttributionReport(payload: reportPayload)
    }
    
    /// Persist AJ data to storage
    private func ko_persistAJData(source: ADJAttribution?) -> Bool {
        if source == nil {
            return false
        }
        
        let dictionary = source!.dictionary()
        if dictionary == nil {
            return false
        }
        
        let jsonAttempt = try? JSONSerialization.data(withJSONObject: dictionary!, options: [])
        if jsonAttempt != nil {
            UserDefaults.standard.set(jsonAttempt!, forKey: "aj_data")
            return true
        }
        
        return false
    }
    
    /// Resolve AJ data from input or storage
    private func ko_resolveAJData(input: ADJAttribution?, persisted: Bool) -> ADJAttribution? {
        if input != nil {
            ko_updateAJDataMap(from: input!)
            return input
        }
        
        let storedData = UserDefaults.standard.data(forKey: "aj_data")
        if storedData == nil {
            return nil
        }
        
        let deserializeAttempt = try? JSONSerialization.jsonObject(with: storedData!, options: [])
        if let dictionary = deserializeAttempt as? [String: Any] {
            let adidValue = dictionary["adid"]
            let adid = (adidValue as? String) ?? ""
            let reconstructed = ADJAttribution.data(withJsonDict: dictionary, adid: adid)
            if reconstructed != nil {
                ko_updateAJDataMap(from: reconstructed!)
            }
            return reconstructed
        }
        
        return nil
    }
    
    /// Update AJ data map in KoApp
    private func ko_updateAJDataMap(from attribution: ADJAttribution) {
        var dataMap: [String: String] = [:]
        dataMap["network"] = ko_encodeURLComponent(attribution.network ?? "")
        dataMap["adgroup"] = ko_encodeURLComponent(attribution.adgroup ?? "")
        dataMap["creative"] = ko_encodeURLComponent(attribution.creative ?? "")
        dataMap["campaign"] = ko_encodeURLComponent(attribution.campaign ?? "")
        KoApp.default.ko_ajData = dataMap
    }
    
    /// Build AJ report payload
    private func ko_buildAJReportPayload(attribution: ADJAttribution) -> [String: Any] {
        let appContext = ko_extractAJAppContext()
        let ajFields = ko_extractAJFields(from: attribution)
        
        var payload: [String: Any] = [:]
        payload["pkg"] = appContext.pkg
        payload["ver"] = appContext.version
        payload["device-id"] = appContext.deviceId
        payload["userId"] = appContext.userId
        payload["utmSource"] = ajFields.utmSource
        payload["adgroupId"] = ajFields.adgroupId
        payload["adsetId"] = ajFields.adsetId
        payload["campaignId"] = ajFields.campaignId
        payload["attributionSdk"] = appContext.attributionSdk
        payload["attributionSdkVer"] = appContext.ajVersion
        payload["adset"] = ""
        payload["afStatus"] = ""
        payload["agency"] = ""
        payload["afChannel"] = ""
        payload["campaign"] = ""
        
        return payload
    }
    
    /// Extract AJ app context
    private func ko_extractAJAppContext() -> (deviceId: String, userId: String, version: String, pkg: String, attributionSdk: String, ajVersion: String) {
        let uuid = KoApp.default.ko_uuid
        let userId = KoApp.default.ko_userId
        let versionInfo = Bundle.main.infoDictionary?["CFBundleShortVersionString"]
        let version = (versionInfo as? String) ?? ""
        let identifier = KoApp.default.ko_pkg
        let attributionSdk = KoApp.default.ko_attribution_sdk
        let ajVer = Adjust.sdkVersion() ?? ""
        
        return (deviceId: uuid, userId: userId, version: version, pkg: identifier, attributionSdk: attributionSdk, ajVersion: ajVer)
    }
    
    /// Extract AJ specific fields
    private func ko_extractAJFields(from attribution: ADJAttribution) -> (utmSource: String, adgroupId: String, adsetId: String, campaignId: String) {
        let networkValue = attribution.network ?? ""
        let adgroupValue = attribution.adgroup ?? ""
        let creativeValue = attribution.creative ?? ""
        let campaignValue = attribution.campaign ?? ""
        
        let utmSource = ko_encodeURLComponent(networkValue)
        let adgroupId = ko_encodeURLComponent(adgroupValue)
        let adsetId = ko_encodeURLComponent(creativeValue)
        let campaignId = ko_encodeURLComponent(campaignValue)
        
        return (utmSource: utmSource, adgroupId: adgroupId, adsetId: adsetId, campaignId: campaignId)
    }
    
    /// Send attribution report to server
    private func ko_sendAttributionReport(payload: [String: Any]) {
        let targetURL = KoApp.default.ko_ascribeRecordReqs
        ko_networkClient.ko_post(url: targetURL, parameters: payload, completion: { _ in })
    }
}
