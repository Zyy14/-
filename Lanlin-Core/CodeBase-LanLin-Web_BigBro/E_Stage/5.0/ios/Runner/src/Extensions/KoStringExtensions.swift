//
//  KoStringExtensions.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import UIKit

extension String {

    public var ko_localized: String {
        let ko_translate: (KoLanguageManager) -> String = { $0.ko_localizedText(self) }
        guard let manager = KoLanguageManagerHolder.ko_shared else { return self }
        return ko_translate(manager)
    }

    public var ko_isEmpty: Bool {
        let trimmed = self.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.count == 0 {
            return true
        }
        return false
    }
}

enum KoLanguageManagerHolder {
    static var ko_shared: KoLanguageManager? = KoLanguageManager.ko_shared
}
