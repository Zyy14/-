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
        var sysinfo = utsname()
        uname(&sysinfo)
        return ko_machineString(sysinfo)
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
        let cfLocale = CFLocaleCopyCurrent()
        let cfValue = CFLocaleGetValue(cfLocale, CFLocaleKey.languageCode)
        guard let code = cfValue as? String else {
            return "en"
        }
        if code.isEmpty {
            return "en"
        }
        return code
    }
    
    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        let identifier = Locale.current.identifier
        let components = NSLocale.components(fromLocaleIdentifier: identifier)
        if let region = components[NSLocale.Key.countryCode.rawValue] {
            if region.isEmpty == false {
                return region
            }
        }
        return "US"
    }
    
    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        return TimeZone.current.identifier
    }
    
    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        return Locale.current.identifier
    }
    
    // MARK: - Private Methods
    
    /// 通过反射遍历元组提取机器型号字符串
    private func ko_machineString(_ info: utsname) -> String {
        var machine = info.machine
        let mirror = Mirror(reflecting: machine)
        var bytes: [UInt8] = []
        for child in mirror.children {
            guard let byte = child.value as? Int8 else { continue }
            if byte == 0 { break }
            bytes.append(UInt8(bitPattern: byte))
        }
        return String(bytes: bytes, encoding: .utf8) ?? ""
    }
}
