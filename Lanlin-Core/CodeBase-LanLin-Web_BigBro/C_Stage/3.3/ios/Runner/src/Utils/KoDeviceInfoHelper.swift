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
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
    }
    
    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        return UIDevice.current.systemVersion
    }
    
    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        return Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
    }
    
    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        return Bundle.main.bundleIdentifier ?? ""
    }
    
    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        return Locale.current.languageCode ?? "en"
    }
    
    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        return Locale.current.regionCode ?? "US"
    }
    
    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        return TimeZone.current.identifier
    }
    
    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        return Locale.current.identifier
    }
}
