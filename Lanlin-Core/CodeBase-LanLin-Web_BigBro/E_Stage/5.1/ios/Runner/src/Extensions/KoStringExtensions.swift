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
        guard let manager = KoLanguageManagerHolder.ko_shared else {
            return self
        }
        let result = manager.ko_localizedText(self)
        return result
    }

    public var ko_isEmpty: Bool {
        let charset = CharacterSet.whitespacesAndNewlines
        return self.unicodeScalars.allSatisfy { charset.contains($0) }
    }
}

struct KoLanguageManagerHolder {
    static var ko_shared: KoLanguageManager? = KoLanguageManager.ko_shared
}
