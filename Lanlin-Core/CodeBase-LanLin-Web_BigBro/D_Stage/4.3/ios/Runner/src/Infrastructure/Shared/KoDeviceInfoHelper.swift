//
//  KoDeviceInfoHelper.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// 系统信息读取协议
private protocol KoSystemInfoProvider {
    func ko_resolve() -> String
}

/// 硬件标识适配器
private struct KoMachineAdapter: KoSystemInfoProvider {
    func ko_resolve() -> String {
        var info = utsname()
        uname(&info)
        let result = withUnsafeBytes(of: &info.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
        return result
    }
}

/// 设备信息辅助类
public class KoDeviceInfoHelper {
    // MARK: - Public Methods

    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        let adapter: KoSystemInfoProvider = KoMachineAdapter()
        return adapter.ko_resolve()
    }

    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        return ko_fetchFromDevice { UIDevice.current.systemVersion }
    }

    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        return ko_fetchBundleInfo(key: "CFBundleShortVersionString")
    }

    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        return ko_fetchFromBundle { Bundle.main.bundleIdentifier }
    }

    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        return ko_fetchLocaleField(extractor: { $0.languageCode }, fallback: "en")
    }

    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        return ko_fetchLocaleField(extractor: { $0.regionCode }, fallback: "US")
    }

    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        return ko_fetchFromTimeZone { TimeZone.current.identifier }
    }

    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        return ko_fetchFromLocale { Locale.current.identifier }
    }

    // MARK: - Private Dispatch Helpers

    /// 从 UIDevice 分发读取
    private func ko_fetchFromDevice(_ block: () -> String) -> String {
        return block()
    }

    /// 从 Bundle.infoDictionary 按 key 分发读取
    private func ko_fetchBundleInfo(key: String) -> String {
        let dict = Bundle.main.infoDictionary
        return dict?[key] as? String ?? ""
    }

    /// 从 Bundle 分发读取
    private func ko_fetchFromBundle(_ block: () -> String?) -> String {
        return block() ?? ""
    }

    /// 从 Locale 按策略分发读取字段
    private func ko_fetchLocaleField(extractor: (Locale) -> String?, fallback: String) -> String {
        let locale = Locale.current
        return extractor(locale) ?? fallback
    }

    /// 从 TimeZone 分发读取
    private func ko_fetchFromTimeZone(_ block: () -> String) -> String {
        return block()
    }

    /// 从 Locale 分发读取非 Optional 字段
    private func ko_fetchFromLocale(_ block: () -> String) -> String {
        return block()
    }
}
