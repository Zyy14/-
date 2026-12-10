//
//  KoStringExtensions.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// String utility class
public class KoStringUtil {
    
    /// Get localized string
    public static func ko_localized(text: String) -> String {
        let container = KoDependencyContainer.default
        let service = container.ko_languageService
        
        var result: String
        let localizedOutput = service.ko_localizedText(text)
        result = localizedOutput
        
        return result
    }
    
    /// Check if string is empty or whitespace only
    public static func ko_isEmpty(text: String) -> Bool {
        let characterSet = CharacterSet.whitespacesAndNewlines
        var trimmed = text
        trimmed = trimmed.trimmingCharacters(in: characterSet)
        
        var checkResult: Bool
        let length = trimmed.count
        if length == 0 {
            checkResult = true
        } else {
            checkResult = false
        }
        
        return checkResult
    }
}
