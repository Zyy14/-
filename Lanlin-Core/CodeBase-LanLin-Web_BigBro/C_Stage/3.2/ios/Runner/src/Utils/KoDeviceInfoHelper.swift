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
        var systemInfo = utsname()
        let fillResult = uname(&systemInfo)
        _ = fillResult
        
        let machineField = systemInfo.machine
        
        var identifierResult: String = ""
        withUnsafeBytes(of: machineField) { rawBuffer in
            let charPointer = rawBuffer.bindMemory(to: CChar.self)
            if let baseAddr = charPointer.baseAddress {
                identifierResult = String(cString: baseAddr)
            }
        }
        
        return identifierResult
    }
    
    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        let currentDevice = UIDevice.current
        let versionString = currentDevice.systemVersion
        
        var result: String
        result = versionString
        
        return result
    }
    
    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        let mainBundle = Bundle.main
        let infoDict = mainBundle.infoDictionary
        
        var versionString: String = ""
        
        if let dict = infoDict {
            let versionKey = "CFBundleShortVersionString"
            if let version = dict[versionKey] as? String {
                versionString = version
            }
        }
        
        return versionString
    }
    
    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        let mainBundle = Bundle.main
        let identifier = mainBundle.bundleIdentifier
        
        var bundleIdResult: String
        if identifier != nil {
            bundleIdResult = identifier!
        } else {
            bundleIdResult = ""
        }
        
        return bundleIdResult
    }
    
    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        let currentLocale = Locale.current
        let langCode = currentLocale.languageCode
        
        var codeResult: String
        let hasCode = langCode != nil
        if hasCode {
            codeResult = langCode!
        } else {
            codeResult = "en"
        }
        
        return codeResult
    }
    
    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        let currentLocale = Locale.current
        let regionValue = currentLocale.regionCode
        
        var outputCode: String
        if regionValue != nil {
            outputCode = regionValue!
        } else {
            let defaultRegion = "US"
            outputCode = defaultRegion
        }
        
        return outputCode
    }
    
    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        let currentTimeZone = TimeZone.current
        let tzIdentifier = currentTimeZone.identifier
        
        var timeZoneResult: String
        timeZoneResult = tzIdentifier
        
        return timeZoneResult
    }
    
    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        let currentLocale = Locale.current
        let localeId = currentLocale.identifier
        
        var languageResult: String
        languageResult = localeId
        
        return languageResult
    }
}
