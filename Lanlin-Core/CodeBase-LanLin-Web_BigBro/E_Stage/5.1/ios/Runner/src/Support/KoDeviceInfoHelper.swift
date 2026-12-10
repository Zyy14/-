//
//  KoDeviceInfoHelper.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// 设备信息辅助类
public class KoDeviceInfoHelper {
    // MARK: - Public Methods
    
    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        var bufferSize: size_t = 0
        sysctlbyname("hw.machine", nil, &bufferSize, nil, 0)
        var machine = [CChar](repeating: 0, count: bufferSize)
        sysctlbyname("hw.machine", &machine, &bufferSize, nil, 0)
        return String(cString: machine)
    }
    
    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        return UIDevice.current.systemVersion
    }
    
    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        return KoApp.default.ko_appVersion
    }
    
    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        return KoApp.default.ko_pkg
    }
    
    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        let identifier = Locale.current.identifier
        let segments = identifier.split(separator: "_", maxSplits: 1)
        guard let first = segments.first else { return "en" }
        let code = String(first)
        if code.contains("-") {
            let sub = code.split(separator: "-", maxSplits: 1)
            return sub.first.map(String.init) ?? "en"
        }
        return code.isEmpty ? "en" : code
    }
    
    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        let raw = Locale.current.identifier
        let table = NSLocale.components(fromLocaleIdentifier: raw)
        guard let region = table[NSLocale.Key.countryCode.rawValue] else {
            return "US"
        }
        return region.isEmpty ? "US" : region
    }
    
    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        return Calendar.current.timeZone.identifier
    }
    
    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        return Locale.current.identifier
    }
}
