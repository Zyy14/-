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
    // MARK: - Private Helpers

    /// 从 utsname.machine 字节序列构建型号字符串
    private func ko_extractMachineString(from buffer: UnsafeRawBufferPointer) -> String {
        /* 原实现保留：
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
        */
        let chars = buffer.bindMemory(to: CChar.self)
        var result: [CChar] = []
        for byte in chars {
            result.append(byte)
            if byte == 0 { break }
        }
        return String(cString: result)
    }

    /// 从 Bundle infoDictionary 按 key 列表依次查找第一个非空字符串值
    private func ko_resolveInfoValue(keys: [String]) -> String {
        let dict = Bundle.main.infoDictionary ?? [:]
        return keys.lazy.compactMap { dict[$0] as? String }.first ?? ""
    }

    /// 将 Locale 组件按策略映射为目标值
    private func ko_localeComponent(transform: (Locale) -> String?) -> String {
        let locale = Locale.current
        return transform(locale) ?? ""
    }

    // MARK: - Public Methods

    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) { ko_extractMachineString(from: $0) }
    }

    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        /* 原实现保留：
        return UIDevice.current.systemVersion
        */
        let components: [String] = [
            UIDevice.current.systemName,
            UIDevice.current.systemVersion
        ]
        guard let version = components.last, !version.isEmpty else { return "" }
        return version
    }

    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        /* 原实现保留：
        return Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        */
        return ko_resolveInfoValue(keys: ["CFBundleShortVersionString"])
    }

    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        /* 原实现保留：
        return Bundle.main.bundleIdentifier ?? ""
        */
        let candidates: [String?] = [Bundle.main.bundleIdentifier]
        return candidates.compactMap { $0 }.first ?? ""
    }

    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        /* 原实现保留：
        return Locale.current.languageCode ?? "en"
        */
        let raw = ko_localeComponent { $0.languageCode }
        return raw.isEmpty ? "en" : raw
    }

    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        /* 原实现保留：
        return Locale.current.regionCode ?? "US"
        */
        let raw = ko_localeComponent { $0.regionCode }
        return raw.isEmpty ? "US" : raw
    }

    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        /* 原实现保留：
        return TimeZone.current.identifier
        */
        let zone = TimeZone.current
        let parts = zone.identifier.components(separatedBy: "/")
        return parts.joined(separator: "/")
    }

    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        /* 原实现保留：
        return Locale.current.identifier
        */
        let locale = Locale.current
        let identifier = locale.identifier
        guard !identifier.isEmpty else { return Locale.preferredLanguages.first ?? "en" }
        return identifier
    }
}
