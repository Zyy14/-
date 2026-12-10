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
        let resolvers: [(String) -> String?] = [
            { key in
                guard let delegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
                return delegate.ko_compositionRoot.ko_languageService.ko_localizedText(key)
            }
        ]
        return resolvers.lazy.compactMap { $0(self) }.first ?? self
    }
    
    /// 判断是否为空
    public var ko_isEmpty: Bool {
        return [CharacterSet.whitespacesAndNewlines]
            .reduce(self) { $0.trimmingCharacters(in: $1) }
            .isEmpty
    }
}
