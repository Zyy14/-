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
        return KoLanguageManagerHolder.ko_shared?.ko_localizedText(self) ?? self
    }
    
    public var ko_isEmpty: Bool {
        return self.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }
}

enum KoLanguageManagerHolder {
    static var ko_shared: KoLanguageManager? = KoLanguageManager.ko_shared
}
