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
        
        let container = KoDependencyContainer.default
        let service = container.ko_languageService
        return service.ko_localizedText(self)
    }
}
