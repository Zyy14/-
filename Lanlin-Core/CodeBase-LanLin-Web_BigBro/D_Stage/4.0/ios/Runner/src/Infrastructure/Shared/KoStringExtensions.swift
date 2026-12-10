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

    /// 本地化字符串（经 `KoLanguageManager`）
    public func ko_translate() -> String {
        if let root = (UIApplication.shared.delegate as? AppDelegate)?.ko_compositionRoot {
            return root.ko_languageService.ko_localizedText(self)
        }
        return self
    }
}
