//
//  KoStringExtensions.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// String扩展
extension String {
    
    /// 本地化字符串
    public var ko_localized: String {
        return String.ko_resolveLocalized(self)
    }
    
    private static func ko_resolveLocalized(_ s: String) -> String {
        return KoDependencyContainer.default.ko_languageService.ko_localizedText(s)
    }
}
