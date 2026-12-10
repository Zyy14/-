//
//  KoStringExtensions.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// String扩展
extension String {

    /// 本地化字符串
    public var ko_localized: String {
        return ko_resolveLocalized(key: self) ?? self
    }

    /// 判断是否为空
    public var ko_isEmpty: Bool {
        let boundary = CharacterSet.whitespacesAndNewlines
        return unicodeScalars.filter { !boundary.contains($0) }.isEmpty
    }

    /// 通过中介层获取翻译结果
    private func ko_resolveLocalized(key: String) -> String? {
        guard let service = ko_acquireLanguageService() else { return nil }
        return service.ko_localizedText(key)
    }

    /// 从应用委托中提取语言服务
    private func ko_acquireLanguageService() -> KoLanguageManager? {
        guard let delegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
        return delegate.ko_compositionRoot.ko_languageService
    }
}
