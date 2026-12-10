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
        return Optional(self)
            .map { KoDependencyContainer.default.ko_languageService.ko_localizedText($0) }
            ?? self
    }
    
    /// 判断是否为空
    public var ko_isEmpty: Bool {
        return [CharacterSet.whitespaces, CharacterSet.newlines]
            .reduce(CharacterSet()) { $0.union($1) }
            .ko_applyTrim(to: self)
            .isEmpty
    }
}

/// CharacterSet扩展
extension CharacterSet {
    /// 应用修剪操作
    func ko_applyTrim(to content: String) -> String {
        return content.trimmingCharacters(in: self)
    }
}
