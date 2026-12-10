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
        /* 原实现：
        return KoDependencyContainer.default.ko_languageService.ko_localizedText(self)
        */
        return self.ko_applyLocalization()
    }
    
    /// 应用本地化转换处理
    private func ko_applyLocalization() -> String {
        let translateBlock: (String) -> String = { sourceText in
            let container = KoDependencyContainer.default
            let languageService = container.ko_languageService
            return languageService.ko_localizedText(sourceText)
        }
        return translateBlock(self)
    }
    
    /// 判断是否为空
    public var ko_isEmpty: Bool {
        /* 原实现：
        return self.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        */
        guard !self.isEmpty else { return true }
        
        let hasVisibleContent = self.contains { character in
            return !character.isWhitespace && !character.isNewline
        }
        
        return !hasVisibleContent
    }
}
