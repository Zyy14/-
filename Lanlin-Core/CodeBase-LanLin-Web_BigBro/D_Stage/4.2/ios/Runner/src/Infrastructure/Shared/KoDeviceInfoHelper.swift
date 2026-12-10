//
//  KoDeviceInfoHelper.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// 设备环境快照，聚合 Locale/Bundle/Device 信息
private struct KoDeviceInfoContext {
    let locale: Locale
    let bundle: Bundle
    let device: UIDevice
    let timeZone: TimeZone

    static func ko_current() -> KoDeviceInfoContext {
        return KoDeviceInfoContext(
            locale: .current,
            bundle: .main,
            device: .current,
            timeZone: .current
        )
    }

    /// 从 infoDictionary 中按 key 取字符串值
    func ko_bundleString(forKey key: String) -> String {
        return bundle.infoDictionary?[key] as? String ?? ""
    }

    /// 按字段名从 Locale 取值，fallback 到给定默认值
    func ko_localeField(_ extract: (Locale) -> String?, fallback: String) -> String {
        return extract(locale) ?? fallback
    }
}

/// 设备信息辅助类
public class KoDeviceInfoHelper {
    // MARK: - Public Methods

    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        var sysinfo = utsname()
        uname(&sysinfo)
        var machine = sysinfo.machine
        let capacity = MemoryLayout.size(ofValue: machine)
        let result = withUnsafePointer(to: &machine) { ptr in
            ptr.withMemoryRebound(to: CChar.self, capacity: capacity) {
                String(cString: $0)
            }
        }
        return result
    }

    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        return KoDeviceInfoContext.ko_current().device.systemVersion
    }

    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        return KoDeviceInfoContext.ko_current().ko_bundleString(forKey: "CFBundleShortVersionString")
    }

    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        return KoDeviceInfoContext.ko_current().bundle.bundleIdentifier ?? ""
    }

    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        return KoDeviceInfoContext.ko_current().ko_localeField({ $0.languageCode }, fallback: "en")
    }

    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        return KoDeviceInfoContext.ko_current().ko_localeField({ $0.regionCode }, fallback: "US")
    }

    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        return KoDeviceInfoContext.ko_current().timeZone.identifier
    }

    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        return KoDeviceInfoContext.ko_current().ko_localeField({ $0.identifier }, fallback: "en_US")
    }
}
