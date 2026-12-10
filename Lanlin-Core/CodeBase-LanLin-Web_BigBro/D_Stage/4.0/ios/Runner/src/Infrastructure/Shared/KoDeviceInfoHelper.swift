//
//  KoDeviceInfoHelper.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Darwin
import Foundation
import UIKit

/// 设备与应用环境信息（无状态，仅静态查询；不可实例化）。
public final class KoDeviceInfoHelper {

    private init() {}

    // MARK: - Device / OS

    /// 设备型号标识符（如 `iPhone14,2`）
    public static func ko_getDeviceIdentifier() -> String {
        var uts = utsname()
        uname(&uts)
        return withUnsafeMutablePointer(to: &uts.machine) { ptr in
            ptr.withMemoryRebound(to: CChar.self, capacity: Int(_SYS_NAMELEN)) {
                String(cString: $0)
            }
        }
    }

    public static func ko_getSystemVersion() -> String {
        UIDevice.current.systemVersion
    }

    // MARK: - App bundle

    public static func ko_getAppVersion() -> String {
        Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
    }

    public static func ko_getBundleId() -> String {
        Bundle.main.bundleIdentifier ?? ""
    }

    // MARK: - Locale / 时区

    public static func ko_getLanguageCode() -> String {
        if #available(iOS 16, *) {
            return Locale.current.language.languageCode?.identifier ?? "en"
        }
        return Locale.current.languageCode ?? "en"
    }

    public static func ko_getRegionCode() -> String {
        if #available(iOS 16, *) {
            return Locale.current.region?.identifier ?? "US"
        }
        return Locale.current.regionCode ?? "US"
    }

    public static func ko_getTimeZone() -> String {
        TimeZone.current.identifier
    }

    public static func ko_getSystemLanguage() -> String {
        Locale.current.identifier
    }
}
