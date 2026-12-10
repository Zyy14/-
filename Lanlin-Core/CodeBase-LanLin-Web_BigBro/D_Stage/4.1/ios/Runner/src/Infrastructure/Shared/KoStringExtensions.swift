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
        /* 原实现保留：
        if let root = (UIApplication.shared.delegate as? AppDelegate)?.ko_compositionRoot {
            return root.ko_languageService.ko_localizedText(self)
        }
        return self
        */
        return ko_resolveLocalized()
    }
    
    /// 判断是否为空
    public var ko_isEmpty: Bool {
        return self.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }
    
    /// 通过语言服务解析本地化文本
    private func ko_resolveLocalized() -> String {
        let delegate = UIApplication.shared.delegate
        guard let appDelegate = delegate as? AppDelegate else { return self }
        return appDelegate.ko_compositionRoot.ko_languageService.ko_localizedText(self)
    }
}
