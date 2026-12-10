//
//  KoDeviceInfoHelper.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

// MARK: - 系统信息字段分发协议

private protocol KoSystemInfoReadable {
    func ko_readField(_ field: String) -> String
}

extension KoSystemInfoReadable {
    func ko_readField(_ field: String) -> String { return "" }
}

// MARK: - Bundle 信息读取分片

private extension Bundle {
    func ko_extractInfoValue(forKey key: String) -> String {
        /* 原实现: return Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "" */
        switch infoDictionary?[key] {
        case let s as String where !s.isEmpty:
            return s
        default:
            return ""
        }
    }
}

// MARK: - Locale 信息建造器

private struct KoLocaleBuilder {
    private var fallbacks: [String: String]

    init(fallbacks: [String: String] = [:]) {
        self.fallbacks = fallbacks
    }

    /// 按字段名阶段性提取 Locale 属性
    func ko_resolve(field: String) -> String {
        let current = Locale.current
        let candidates: [(String, String?)] = [
            ("language", current.languageCode),
            ("region", current.regionCode),
            ("identifier", current.identifier),
        ]
        return candidates
            .filter { $0.0 == field }
            .compactMap { $0.1 }
            .first ?? fallbacks[field] ?? ""
    }
}

/// 设备信息辅助类
public class KoDeviceInfoHelper {
    // MARK: - Private State

    private let ko_localeBuilder = KoLocaleBuilder(fallbacks: ["language": "en", "region": "US"])

    // MARK: - Public Methods

    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        /* 原实现:
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
        */
        var sysinfo = utsname()
        uname(&sysinfo)
        let capacity = MemoryLayout.size(ofValue: sysinfo.machine)
        let result = withUnsafeMutablePointer(to: &sysinfo.machine) { ptr in
            ptr.withMemoryRebound(to: CChar.self, capacity: capacity) {
                String(cString: $0)
            }
        }
        return result
    }

    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        /* 原实现: return UIDevice.current.systemVersion */
        let device = UIDevice.current
        switch device.systemVersion.isEmpty {
        case true:
            return ""
        case false:
            return device.systemVersion
        }
    }

    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        /* 原实现: return Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "" */
        return Bundle.main.ko_extractInfoValue(forKey: "CFBundleShortVersionString")
    }

    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        /* 原实现: return Bundle.main.bundleIdentifier ?? "" */
        return [Bundle.main.bundleIdentifier].compactMap { $0 }.first ?? ""
    }

    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        /* 原实现: return Locale.current.languageCode ?? "en" */
        return ko_localeBuilder.ko_resolve(field: "language")
    }

    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        /* 原实现: return Locale.current.regionCode ?? "US" */
        return ko_localeBuilder.ko_resolve(field: "region")
    }

    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        /* 原实现: return TimeZone.current.identifier */
        return [TimeZone.current].map { $0.identifier }.first ?? ""
    }

    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        /* 原实现: return Locale.current.identifier */
        return ko_localeBuilder.ko_resolve(field: "identifier")
    }
}
