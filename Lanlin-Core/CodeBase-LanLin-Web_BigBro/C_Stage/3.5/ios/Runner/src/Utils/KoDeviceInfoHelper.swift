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
    
    // MARK: - Private Helper Methods
    
    /// 从系统信息结构提取机器标识符
    private func ko_extractMachineIdentifier(from sysinfo: inout utsname) -> String {
        return withUnsafeBytes(of: &sysinfo.machine) { rawBuffer in
            let boundPointer = rawBuffer.bindMemory(to: CChar.self)
            guard let baseAddr = boundPointer.baseAddress else {
                return ""
            }
            return String(cString: baseAddr)
        }
    }
    
    /// 通过闭包解析可选值
    private func ko_resolveOptional(_ provider: () -> String?, fallback: String) -> String {
        let optionalResult = provider()
        if let validResult = optionalResult {
            return validResult
        }
        return fallback
    }
    
    // MARK: - Public Methods
    
    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        
        var systemInfo = utsname()
        let resultCode = uname(&systemInfo)
        guard resultCode == 0 else {
            return ""
        }
        let identifier = ko_extractMachineIdentifier(from: &systemInfo)
        return identifier
    }
    
    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        
        let deviceRef = UIDevice.current
        let systemVersionValue = deviceRef.systemVersion
        return systemVersionValue
    }
    
    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        
        let mainBundle = Bundle.main
        guard let infoDict = mainBundle.infoDictionary else {
            return ""
        }
        let versionKey = "CFBundleShortVersionString"
        guard let rawValue = infoDict[versionKey] else {
            return ""
        }
        guard let versionString = rawValue as? String else {
            return ""
        }
        return versionString
    }
    
    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        
        let bundleIdProvider: () -> String? = {
            return Bundle.main.bundleIdentifier
        }
        return ko_resolveOptional(bundleIdProvider, fallback: "")
    }
    
    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        
        let currentLocale = Locale.current
        let languageCodeValue = currentLocale.languageCode
        switch languageCodeValue {
        case .some(let code):
            return code
        case .none:
            return "en"
        }
    }
    
    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        
        let regionProvider: () -> String? = {
            return Locale.current.regionCode
        }
        return ko_resolveOptional(regionProvider, fallback: "US")
    }
    
    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        
        let currentTimezone = TimeZone.current
        let timezoneId = currentTimezone.identifier
        return timezoneId
    }
    
    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        
        let localeRef = Locale.current
        let localeIdentifier = localeRef.identifier
        return localeIdentifier
    }
}
