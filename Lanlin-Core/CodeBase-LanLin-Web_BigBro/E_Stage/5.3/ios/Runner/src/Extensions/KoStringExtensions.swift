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
        let resolved = KoLanguageManagerHolder.ko_shared.flatMap { manager -> String? in
            return manager.ko_localizedText(self)
        }
        if let text = resolved {
            return text
        }
        return self
    }
    
    public var ko_isEmpty: Bool {
        let nonBlankFound = self.unicodeScalars.contains { scalar in
            !CharacterSet.whitespacesAndNewlines.contains(scalar)
        }
        return !nonBlankFound
    }
}

final class KoLanguageManagerHolder {
    private init() {}
    static var ko_shared: KoLanguageManager? = KoLanguageManager.ko_shared
}
