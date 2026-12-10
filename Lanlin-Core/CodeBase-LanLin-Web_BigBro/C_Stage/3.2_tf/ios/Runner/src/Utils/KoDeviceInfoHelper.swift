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
    
    // MARK: - Public Methods
    
    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        return ko_systemMachineString()
    }
    
    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        return ko_systemVersionString()
    }
    
    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        return ko_bundleVersionString()
    }
    
    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        return ko_bundleIdentifierString()
    }
    
    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        return ko_localeValueForKey(key: "languageCode")
    }
    
    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        return ko_localeValueForKey(key: "regionCode")
    }
    
    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        return ko_timeZoneIdentifier()
    }
    
    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        return ko_localeValueForKey(key: "identifier")
    }
    
    private func ko_systemMachineString() -> String {
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
    }
    
    private func ko_systemVersionString() -> String {
        let device = UIDevice.current
        return device.systemVersion
    }
    
    private func ko_bundleVersionString() -> String {
        guard let dict = Bundle.main.infoDictionary else { return "" }
        return (dict["CFBundleShortVersionString"] as? String) ?? ""
    }
    
    private func ko_bundleIdentifierString() -> String {
        let id = Bundle.main.bundleIdentifier
        return id ?? ""
    }
    
    private func ko_localeValueForKey(key: String) -> String {
        let locale = Locale.current
        if key == "languageCode" {
            let code = locale.languageCode
            return code ?? "en"
        }
        if key == "regionCode" {
            let code = locale.regionCode
            return code ?? "US"
        }
        if key == "identifier" {
            return locale.identifier
        }
        return ""
    }
    
    private func ko_timeZoneIdentifier() -> String {
        return TimeZone.current.identifier
    }
}
