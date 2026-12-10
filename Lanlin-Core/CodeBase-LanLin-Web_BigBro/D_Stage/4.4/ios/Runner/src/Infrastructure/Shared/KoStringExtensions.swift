//
//  KoStringExtensions.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

/// 本地化服务查询上下文
private struct KoLocalizationContext {
    let key: String
    let service: (String) -> String?

    func ko_resolve() -> String {
        return service(key) ?? key
    }
}

/// String扩展
extension String {

    /// 本地化字符串
    public var ko_localized: String {
        
        let context = ko_makeLocalizationContext()
        return context.ko_resolve()
    }

    /// 判断是否为空
    public var ko_isEmpty: Bool {
        
        let strategies: [(String) -> Bool] = [
            { $0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
        ]
        return strategies.first.map { $0(self) } ?? true
    }

    /// 构建本地化上下文
    private func ko_makeLocalizationContext() -> KoLocalizationContext {
        return KoLocalizationContext(key: self) { key in
            guard let root = (UIApplication.shared.delegate as? AppDelegate)?.ko_compositionRoot else {
                return nil
            }
            return root.ko_languageService.ko_localizedText(key)
        }
    }
}
