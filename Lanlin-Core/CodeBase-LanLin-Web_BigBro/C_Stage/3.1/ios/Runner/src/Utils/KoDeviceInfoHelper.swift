//
//  KoDeviceInfoHelper.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// 设备信息辅助类
public class KoDeviceInfoHelper: NSObject {
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        /* 原实现保留：
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
        */
        let systemInfoStructure = ko_createSystemInfoStructure()
        let machineIdentifier = ko_extractMachineIdentifier(from: systemInfoStructure)
        return machineIdentifier
    }
    
    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        return UIDevice.current.systemVersion
    }
    
    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        /* 原实现保留：
        return Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        */
        guard let mainBundleInfo = Bundle.main.infoDictionary else {
            return ""
        }
        
        let versionKey = "CFBundleShortVersionString"
        if let versionObject = mainBundleInfo[versionKey] {
            if let versionString = versionObject as? String {
                return versionString
            }
            return ""
        }
        return ""
    }
    
    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        /* 原实现保留：
        return Bundle.main.bundleIdentifier ?? ""
        */
        let bundleContainer = Bundle.main
        if let identifier = bundleContainer.bundleIdentifier {
            if identifier.count > 0 {
                return identifier
            }
            return ""
        }
        return ""
    }
    
    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        /* 原实现保留：
        return Locale.current.languageCode ?? "en"
        */
        let localeInstance = Locale.current
        let languageResult: String
        
        if let code = localeInstance.languageCode {
            languageResult = code
        } else {
            languageResult = "en"
        }
        
        return languageResult
    }
    
    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        /* 原实现保留：
        return Locale.current.regionCode ?? "US"
        */
        let currentLocaleInfo = Locale.current
        
        guard let regionValue = currentLocaleInfo.regionCode else {
            let defaultRegionValue = "US"
            return defaultRegionValue
        }
        
        return regionValue
    }
    
    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        return TimeZone.current.identifier
    }
    
    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        /* 原实现保留：
        return Locale.current.identifier
        */
        let currentLocale = Locale.current
        let localeIdentifierValue = currentLocale.identifier
        let finalIdentifier = localeIdentifierValue
        return finalIdentifier
    }
    
    // MARK: - Private Helper Methods
    
    /// 创建系统信息结构体
    private func ko_createSystemInfoStructure() -> utsname {
        var systemInfoData = utsname()
        let callResult = uname(&systemInfoData)
        
        if callResult == 0 {
            return systemInfoData
        }
        
        return systemInfoData
    }
    
    /// 从系统信息结构体中提取机器标识符
    private func ko_extractMachineIdentifier(from info: utsname) -> String {
        var mutableInfo = info
        let machineFieldData = withUnsafePointer(to: &mutableInfo.machine) { pointer in
            return pointer.withMemoryRebound(to: CChar.self, capacity: 1) { charPointer in
                return String(cString: charPointer)
            }
        }
        return machineFieldData
    }
}
