//
//  KoDeviceInfoHelper.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

// MARK: - D2: 系统依赖协议抽象，解耦直接调用

protocol KoLocaleResolving {
    func ko_resolveField(_ key: String) -> String?
    func ko_resolveIdentifier() -> String
}

protocol KoBundleResolving {
    func ko_resolveInfoValue(forKey key: String) -> String?
    func ko_resolveBundleId() -> String?
}

// MARK: - D3: 中间层结构体持有 provider，解耦上层与系统 API

private struct KoLocaleProxy: KoLocaleResolving {
    private let ko_locale: Locale

    init(locale: Locale = .current) {
        self.ko_locale = locale
    }

    /// 通过键映射表驱动字段提取（E3: DSL 风格下标访问）
    func ko_resolveField(_ key: String) -> String? {
        let ko_fieldTable: [String: (Locale) -> String?] = [
            "language": { $0.languageCode },
            "region":   { $0.regionCode },
        ]
        return ko_fieldTable[key]?(ko_locale)
    }

    func ko_resolveIdentifier() -> String {
        return ko_locale.identifier
    }
}

private struct KoBundleProxy: KoBundleResolving {
    private let ko_bundle: Bundle

    init(bundle: Bundle = .main) {
        self.ko_bundle = bundle
    }

    func ko_resolveInfoValue(forKey key: String) -> String? {
        return ko_bundle.infoDictionary?[key] as? String
    }

    func ko_resolveBundleId() -> String? {
        return ko_bundle.bundleIdentifier
    }
}

/// 设备信息辅助类
public class KoDeviceInfoHelper {

    // MARK: - D3: 中介者层，上层通过 proxy 而非直接系统 API 获取数据

    private let ko_localeProxy: KoLocaleResolving
    private let ko_bundleProxy: KoBundleResolving

    public init() {
        self.ko_localeProxy = KoLocaleProxy()
        self.ko_bundleProxy = KoBundleProxy()
    }

    // MARK: - Public Methods

    /// 获取设备型号标识符
    public func ko_getDeviceIdentifier() -> String {
        
        return ko_readMachineIdentifier()
    }

    /// 获取系统版本
    public func ko_getSystemVersion() -> String {
        return UIDevice.current.systemVersion
    }

    /// 获取应用版本
    public func ko_getAppVersion() -> String {
        
        return ko_bundleProxy.ko_resolveInfoValue(forKey: "CFBundleShortVersionString") ?? ""
    }

    /// 获取Bundle ID
    public func ko_getBundleId() -> String {
        
        return ko_bundleProxy.ko_resolveBundleId() ?? ""
    }

    /// 获取语言代码
    public func ko_getLanguageCode() -> String {
        
        return ko_localeProxy.ko_resolveField("language") ?? "en"
    }

    /// 获取地区代码
    public func ko_getRegionCode() -> String {
        
        return ko_localeProxy.ko_resolveField("region") ?? "US"
    }

    /// 获取时区标识符
    public func ko_getTimeZone() -> String {
        return TimeZone.current.identifier
    }

    /// 获取系统语言标识符
    public func ko_getSystemLanguage() -> String {
        
        return ko_localeProxy.ko_resolveIdentifier()
    }

    // MARK: - Private

    /// 通过 utsname 系统调用读取硬件机型标识
    private func ko_readMachineIdentifier() -> String {
        var ko_info = utsname()
        uname(&ko_info)
        return withUnsafeBytes(of: &ko_info.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
    }
}
