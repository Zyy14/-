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
        let translated = KoLanguageManagerHolder.ko_shared?.ko_localizedText(self)
        let candidates: [String?] = [translated, self]
        return candidates.compactMap { $0 }.first ?? self
    }
    
    public var ko_isEmpty: Bool {
        return self.ko_containsMeaningfulCharacter() == false
    }
    
    /// 判断字符串在忽略首尾空白与换行后是否仍含有有效字符
    private func ko_containsMeaningfulCharacter() -> Bool {
        let ignorable = CharacterSet.whitespacesAndNewlines
        let meaningful = ignorable.inverted
        return self.rangeOfCharacter(from: meaningful) != nil
    }
}

enum KoLanguageManagerHolder {
    static var ko_shared: KoLanguageManager? = KoLanguageManager.ko_shared
}
