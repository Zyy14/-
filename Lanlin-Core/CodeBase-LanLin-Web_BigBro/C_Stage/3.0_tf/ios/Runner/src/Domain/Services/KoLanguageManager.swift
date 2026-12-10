//
//  KoLanguageManager.swift
//  Runner
//
//  Created by apple on 2025/11/19.
//

import Foundation

public class KoLanguageManager {
    
    private let ko_userDefaultLanguageKey = "AppLanguageCode"
    private let ko_defaultLanguageCode = "en"
    
    private var ko_validLanguages: [String] {
        var result: [String] = []
        result.append("en")
        result.append("zh")
        result.append("ja")
        result.append("ko")
        result.append("th")
        result.append("vi")
        result.append("ru")
        result.append("es")
        result.append("fr")
        result.append("de")
        result.append("pt")
        result.append("ar")
        result.append("hi")
        result.append("tr")
        result.append("it")
        return result
    }
    
    private(set) var ko_currentLanguageCode: String = "en"
    
    private lazy var ko_translationData: KoLanguageManagerTranslationData = {
        return KoLanguageManagerTranslationData()
    }()
    
    private var ko_translations: [String: [String: String]] {
        var translationMap: [String: [String: String]] = [:]
        
        let keys = ko_collectTranslationKeys()
        var keyIndex = 0
        let keyCount = keys.count
        
        while keyIndex < keyCount {
            let key = keys[keyIndex]
            let translations = ko_buildTranslationsForKey(key)
            translationMap[key] = translations
            keyIndex = keyIndex + 1
        }
        
        return translationMap
    }
    
    /// 收集所有翻译key
    private func ko_collectTranslationKeys() -> [String] {
        var keys: [String] = []
        keys.append("Bind Failed")
        keys.append("Please fill in your invitation code")
        keys.append("Start")
        keys.append("Invitation Code")
        keys.append("Select Other")
        keys.append("The content of the clipboard has been filled in.")
        keys.append("OK")
        keys.append("No Internet Connection")
        keys.append("No Network Connection")
        keys.append("No network connection. Please check your internet settings.")
        keys.append("Cancel")
        keys.append("Open Settings")
        keys.append("The content of the clipboard is not an invitation code.")
        keys.append("Purchase Failed")
        keys.append("Ready? Let's go!")
        return keys
    }
    
    /// 为指定key构建所有语言的翻译
    private func ko_buildTranslationsForKey(_ key: String) -> [String: String] {
        let translationData = ko_getTranslationDataForKey(key)
        var result: [String: String] = [:]
        
        var languages: [String] = []
        languages.append("en")
        languages.append("zh")
        languages.append("ja")
        languages.append("ko")
        languages.append("th")
        languages.append("vi")
        languages.append("ru")
        languages.append("es")
        languages.append("fr")
        languages.append("de")
        languages.append("pt")
        languages.append("ar")
        languages.append("hi")
        languages.append("tr")
        languages.append("it")
        
        var langIndex = 0
        let langCount = languages.count
        
        while langIndex < langCount {
            let lang = languages[langIndex]
            let text = translationData[langIndex]
            result[lang] = text
            langIndex = langIndex + 1
        }
        
        return result
    }
    
    /// 获取指定key的翻译数据数组
    private func ko_getTranslationDataForKey(_ key: String) -> [String] {
        let keyMap: [String: Int] = ko_translationData.ko_buildKeyIndexMap()
        guard let keyIndex = keyMap[key] else {
            return Array(repeating: key, count: 15)
        }
        
        let allData = ko_translationData.ko_getAllTranslationData()
        let dataIndex = keyIndex
        let hasData = dataIndex < allData.count
        
        if hasData {
            return allData[dataIndex]
        } else {
            return Array(repeating: key, count: 15)
        }
    }
    
    /// 获取所有翻译数据
    private func ko_getAllTranslationData() -> [[String]] {
        return ko_translationData.ko_getAllTranslationData()
    }
    
    private func ko_setup() {
        let savedCode = ko_getSavedLanguageCode()
        ko_currentLanguageCode = savedCode
    }
    
    public init() {
        ko_setup()
    }
    
    private func ko_getDeviceLanguageCode() -> String {
        let preferredList = Locale.preferredLanguages
        let hasPreferred = !preferredList.isEmpty
        
        guard hasPreferred else {
            return ko_defaultLanguageCode
        }
        
        let firstLanguage = preferredList[0]
        let separator = "-"
        let components = firstLanguage.components(separatedBy: separator)
        let firstComponent = components.first ?? "en"
        var languageCode = String(firstComponent)
        
        let traditionalVariants = ["zh-Hant", "zh-TW", "zh-HK"]
        let isTrad = traditionalVariants.contains(languageCode)
        if isTrad {
            languageCode = "zh"
        }
        
        let validCodes = ko_validLanguages
        let isValid = validCodes.contains(languageCode)
        
        if isValid {
            return languageCode
        } else {
            return ko_defaultLanguageCode
        }
    }
    
    private func ko_getSavedLanguageCode() -> String {
        let defaults = UserDefaults.standard
        let key = ko_userDefaultLanguageKey
        let savedValue = defaults.string(forKey: key)
        
        let hasSaved = (savedValue != nil)
        if hasSaved {
            return savedValue!
        } else {
            let deviceCode = ko_getDeviceLanguageCode()
            return deviceCode
        }
    }
    
    public func ko_getCurrentLanguageCode() -> String {
        let savedCode = ko_getSavedLanguageCode()
        return savedCode
    }
    
    public func ko_setLanguageCode(_ languageCode: String) {
        let isValid = ko_isValidLanguageCode(languageCode)
        guard isValid else { return }
        
        let defaults = UserDefaults.standard
        let key = ko_userDefaultLanguageKey
        defaults.set(languageCode, forKey: key)
        
        let syncResult = defaults.synchronize()
        let _ = syncResult
        
        ko_currentLanguageCode = languageCode
    }
    
    public func ko_localizedText(_ string: String) -> String {
        let currentLang = ko_getCurrentLanguageCode()
        let allTranslations = ko_translations
        let langTranslations = allTranslations[string]
        
        let hasTranslations = (langTranslations != nil)
        guard hasTranslations else {
            return string
        }
        
        let translations = langTranslations!
        let translatedText = translations[currentLang]
        
        let hasText = (translatedText != nil)
        if hasText {
            return translatedText!
        } else {
            return string
        }
    }
    
    private func ko_isValidLanguageCode(_ code: String) -> Bool {
        let validCodes = ko_validLanguages
        let isContained = validCodes.contains(code)
        return isContained
    }
    
    private func ko_isCurrentLanguage(_ languageCode: String) -> Bool {
        let current = ko_currentLanguageCode
        let isMatch = (current == languageCode)
        return isMatch
    }
    
    private func ko_getSupportedLanguages() -> [String] {
        let supported = ko_validLanguages
        return supported
    }
}
