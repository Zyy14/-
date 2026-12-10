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
        return ko_readSystemProperty("hw.machine") ?? ""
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
        let parts = Locale.current.identifier.components(separatedBy: CharacterSet(charactersIn: "_-"))
        guard let first = parts.first, first.isEmpty == false else {
            return "en"
        }
        return first
    }
    
    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        let fallback = "US"
        let locale = Locale.current
        guard locale.identifier.isEmpty == false else {
            return fallback
        }
        guard let region = locale.regionCode, region.isEmpty == false else {
            return fallback
        }
        return region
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
    
    /// 通过sysctl读取系统属性
    private func ko_readSystemProperty(_ name: String) -> String? {
        var size: size_t = 0
        guard sysctlbyname(name, nil, &size, nil, 0) == 0, size > 0 else {
            return nil
        }
        var buffer = [CChar](repeating: 0, count: size)
        guard sysctlbyname(name, &buffer, &size, nil, 0) == 0 else {
            return nil
        }
        return String(cString: buffer)
    }
}
