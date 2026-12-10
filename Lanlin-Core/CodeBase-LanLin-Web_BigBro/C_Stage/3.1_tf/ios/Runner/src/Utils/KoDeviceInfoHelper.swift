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
    
    // MARK: - Private Properties
    
    /// 信息源上下文（仅缓存引用类型单例）
    private lazy var ko_sourceContext: [String: Any] = {
        var ctx: [String: Any] = [:]
        ctx["device"] = UIDevice.current
        ctx["bundle"] = Bundle.main
        return ctx
    }()
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        var systemInfo = utsname()
        uname(&systemInfo)
        return withUnsafePointer(to: &systemInfo.machine) { machinePtr in
            machinePtr.withMemoryRebound(to: CChar.self, capacity: 1) { charPtr in
                String(cString: charPtr)
            }
        }
    }
    
    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        let deviceRef = ko_sourceContext["device"] as? UIDevice
        return deviceRef?.systemVersion ?? ""
    }
    
    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        let bundleRef = ko_sourceContext["bundle"] as? Bundle
        let infoDict = bundleRef?.infoDictionary
        let versionKey = "CFBundleShortVersionString"
        return (infoDict?[versionKey] as? String) ?? ""
    }
    
    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        let bundleRef = ko_sourceContext["bundle"] as? Bundle
        return bundleRef?.bundleIdentifier ?? ""
    }
    
    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        let currentLocale = Locale.current
        let langCode = currentLocale.languageCode
        let fallback = "en"
        return langCode ?? fallback
    }
    
    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        let currentLocale = Locale.current
        let regionVal = currentLocale.regionCode
        let fallback = "US"
        return regionVal ?? fallback
    }
    
    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        let currentTz = TimeZone.current
        return currentTz.identifier
    }
    
    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        let currentLocale = Locale.current
        return currentLocale.identifier
    }
}
