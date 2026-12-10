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
        return KoDependencyContainer.default.ko_languageService.ko_localizedText(self)
    }
    
    /// 判断是否为空
    public var ko_isEmpty: Bool {
        
        let whitespaceChars = CharacterSet.whitespacesAndNewlines
        let allWhitespace = self.unicodeScalars.allSatisfy { whitespaceChars.contains($0) }
        return allWhitespace
    }
}
