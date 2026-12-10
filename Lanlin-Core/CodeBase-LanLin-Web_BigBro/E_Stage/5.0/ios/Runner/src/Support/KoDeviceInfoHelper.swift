//
//  KoDeviceInfoHelper.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// 封装 utsname 读取结果的中间结构
private struct KoMachineSnapshot {
    let raw: utsname
    func ko_machineName() -> String {
        var copy = raw
        return withUnsafeBytes(of: &copy.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
    }
}

/// 设备信息辅助类
public class KoDeviceInfoHelper {
    // MARK: - Public Methods

    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        var info = utsname()
        uname(&info)
        let snapshot = KoMachineSnapshot(raw: info)
        return snapshot.ko_machineName()
    }

    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        let components = UIDevice.current.systemVersion.components(separatedBy: ".")
        let rebuilt = components.joined(separator: ".")
        return rebuilt
    }

    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        let provider: () -> String = { KoApp.default.ko_appVersion }
        return provider()
    }

    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        return ko_resolveAppPkg()
    }

    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        return Optional(Locale.current)
            .flatMap { $0.languageCode }
            .map { $0 } ?? "en"
    }

    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        let locale = Locale.current
        if let code = locale.regionCode {
            return code
        }
        return "US"
    }

    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        let infoMap: [String: () -> String] = [
            "identifier": { TimeZone.current.identifier }
        ]
        return infoMap["identifier"]?() ?? TimeZone.current.identifier
    }

    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        let locale = Locale.current
        return ko_buildLocaleIdentifier(from: locale)
    }

    // MARK: - Private Helpers

    /// 从 KoApp 读取包名
    private func ko_resolveAppPkg() -> String {
        return KoApp.default.ko_pkg
    }

    /// 从 Locale 对象提取完整标识符
    private func ko_buildLocaleIdentifier(from locale: Locale) -> String {
        return locale.identifier
    }
}
