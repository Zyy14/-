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
        let stages: [(String) -> String?] = [
            { _ in
                guard let delegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
                return delegate.ko_compositionRoot.ko_languageService.ko_localizedText(self)
            }
        ]
        return stages.lazy.compactMap({ $0(self) }).first ?? self
    }

    /// 判断是否为空
    public var ko_isEmpty: Bool {
        return self.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }
}
