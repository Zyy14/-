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
    
    private lazy var ko_validLanguages: [String] = {
        var list: [String] = []
        list.append("en")
        list.append("zh")
        list.append("ja")
        list.append("ko")
        list.append("th")
        list.append("vi")
        list.append("ru")
        list.append("es")
        list.append("fr")
        list.append("de")
        list.append("pt")
        list.append("ar")
        list.append("hi")
        list.append("tr")
        list.append("it")
        return list
    } ()
    
    private(set) var ko_currentLanguageCode: String = "en"
    
    private lazy var ko_translations: [String: [String: String]] = {
        var map: [String: [String: String]] = [:]

        // Bind Failed
        var bindFailedDict: [String: String] = [:]
        bindFailedDict["en"] = "Bind Failed"
        bindFailedDict["zh"] = "绑定失败"
        bindFailedDict["ja"] = "バインド失敗"
        bindFailedDict["ko"] = "바인딩 실패"
        bindFailedDict["th"] = "การผูกมัดล้มเหลว"
        bindFailedDict["vi"] = "Liên kết thất bại"
        bindFailedDict["ru"] = "Ошибка привязки"
        bindFailedDict["es"] = "Error de vinculación"
        bindFailedDict["fr"] = "Échec de la liaison"
        bindFailedDict["de"] = "Bindung fehlgeschlagen"
        bindFailedDict["pt"] = "Falha na vinculação"
        bindFailedDict["ar"] = "فشل الربط"
        bindFailedDict["hi"] = "बाइंड विफल"
        bindFailedDict["tr"] = "Bağlama Başarısız"
        bindFailedDict["it"] = "Associazione fallita"
        map["Bind Failed"] = bindFailedDict

        // Please fill in your invitation code
        var invitationCodeDict: [String: String] = [:]
        invitationCodeDict["en"] = "Please fill in your invitation code"
        invitationCodeDict["zh"] = "请填写您的邀请码"
        invitationCodeDict["ja"] = "招待コードを入力してください"
        invitationCodeDict["ko"] = "초대 코드를 입력해 주세요"
        invitationCodeDict["th"] = "กรุณากรอกรหัสคำเชิญ"
        invitationCodeDict["vi"] = "Vui lòng điền mã mời của bạn"
        invitationCodeDict["ru"] = "Пожалуйста, введите ваш код приглашения"
        invitationCodeDict["es"] = "Por favor, complete su código de invitación"
        invitationCodeDict["fr"] = "Veuillez remplir votre código d'invitation"
        invitationCodeDict["de"] = "Bitte füllen Sie Ihren Einladungscode aus"
        invitationCodeDict["pt"] = "Por favor, preencha seu código de convite"
        invitationCodeDict["ar"] = "يرجى ملء رمز الدعوة الخاص بك"
        invitationCodeDict["hi"] = "कृपया अपना आमंत्रण कोड भरें"
        invitationCodeDict["tr"] = "Lütfen davet kodunuzu doldurun"
        invitationCodeDict["it"] = "Si prega di compilare il codice di invito"
        map["Please fill in your invitation code"] = invitationCodeDict

        // Start
        var startDict: [String: String] = [:]
        startDict["en"] = "Start"
        startDict["zh"] = "开始"
        startDict["ja"] = "開始"
        startDict["ko"] = "시작"
        startDict["th"] = "เริ่มต้น"
        startDict["vi"] = "Bắt đầu"
        startDict["ru"] = "Начать"
        startDict["es"] = "Comenzar"
        startDict["fr"] = "Commencer"
        startDict["de"] = "Starten"
        startDict["pt"] = "Iniciar"
        startDict["ar"] = "ابدأ"
        startDict["hi"] = "शुरू"
        startDict["tr"] = "Başlat"
        startDict["it"] = "Inizia"
        map["Start"] = startDict

        // Invitation Code
        var invitationCodeTitleDict: [String: String] = [:]
        invitationCodeTitleDict["en"] = "Invitation Code"
        invitationCodeTitleDict["zh"] = "邀请码"
        invitationCodeTitleDict["ja"] = "招待コード"
        invitationCodeTitleDict["ko"] = "초대 코드"
        invitationCodeTitleDict["th"] = "รหัสคำเชิญ"
        invitationCodeTitleDict["vi"] = "Mã mời"
        invitationCodeTitleDict["ru"] = "Код приглашения"
        invitationCodeTitleDict["es"] = "Código de invitación"
        invitationCodeTitleDict["fr"] = "Code d'invitation"
        invitationCodeTitleDict["de"] = "Einladungscode"
        invitationCodeTitleDict["pt"] = "Código de convite"
        invitationCodeTitleDict["ar"] = "رمز الدعوة"
        invitationCodeTitleDict["hi"] = "आमंत्रण कोड"
        invitationCodeTitleDict["tr"] = "Davet Kodu"
        invitationCodeTitleDict["it"] = "Codice invito"
        map["Invitation Code"] = invitationCodeTitleDict

        // Select Other
        var selectOtherDict: [String: String] = [:]
        selectOtherDict["en"] = "Select Other"
        selectOtherDict["zh"] = "选择其他"
        selectOtherDict["ja"] = "他の選択"
        selectOtherDict["ko"] = "다른 선택"
        selectOtherDict["th"] = "เลือกอื่น"
        selectOtherDict["vi"] = "Chọn khác"
        selectOtherDict["ru"] = "Выбрать другое"
        selectOtherDict["es"] = "Seleccionar otro"
        selectOtherDict["fr"] = "Sélectionner autre"
        selectOtherDict["de"] = "Andere auswählen"
        selectOtherDict["pt"] = "Selecionar outro"
        selectOtherDict["ar"] = "اختر آخر"
        selectOtherDict["hi"] = "अन्य चुनें"
        selectOtherDict["tr"] = "Diğerini Seç"
        selectOtherDict["it"] = "Seleziona altro"
        map["Select Other"] = selectOtherDict

        // The content of the clipboard has been filled in.
        var clipboardFilledDict: [String: String] = [:]
        clipboardFilledDict["en"] = "The content of the clipboard has been filled in."
        clipboardFilledDict["zh"] = "剪贴板内容已填充"
        clipboardFilledDict["ja"] = "クリップボードの内容が入力されました"
        clipboardFilledDict["ko"] = "클립보드 내용이 채워졌습니다"
        clipboardFilledDict["th"] = "เนื้อหาของคลิปบอร์ดถูกกรอกแล้ว"
        clipboardFilledDict["vi"] = "Nội dung clipboard đã được điền vào"
        clipboardFilledDict["ru"] = "Содержимое буфера обмена было заполнено"
        clipboardFilledDict["es"] = "El contenido del portapapeles ha sido rellenado"
        clipboardFilledDict["fr"] = "Le contenu du presse-papiers a été rempli"
        clipboardFilledDict["de"] = "Der Inhalt der Zwischenablage wurde ausgefüllt"
        clipboardFilledDict["pt"] = "O conteúdo da área de transferência foi preenchido"
        clipboardFilledDict["ar"] = "تم ملء محتوى الحافظة"
        clipboardFilledDict["hi"] = "क्लिपबोर्ड की सामग्री भर दी गई है"
        clipboardFilledDict["tr"] = "Panodaki içerik dolduruldu"
        clipboardFilledDict["it"] = "Il contenuto degli appunti è stato compilato"
        map["The content of the clipboard has been filled in."] = clipboardFilledDict

        // OK
        var okDict: [String: String] = [:]
        okDict["en"] = "OK"
        okDict["zh"] = "确定"
        okDict["ja"] = "OK"
        okDict["ko"] = "확인"
        okDict["th"] = "ตกลง"
        okDict["vi"] = "OK"
        okDict["ru"] = "OK"
        okDict["es"] = "Aceptar"
        okDict["fr"] = "OK"
        okDict["de"] = "OK"
        okDict["pt"] = "OK"
        okDict["ar"] = "موافق"
        okDict["hi"] = "ठीक"
        okDict["tr"] = "Tamam"
        okDict["it"] = "OK"
        map["OK"] = okDict

        // No Internet Connection
        var noInternetDict: [String: String] = [:]
        noInternetDict["en"] = "No Internet Connection"
        noInternetDict["zh"] = "无网络连接"
        noInternetDict["ja"] = "インターネット接続なし"
        noInternetDict["ko"] = "인터넷 연결 없음"
        noInternetDict["th"] = "ไม่มีการเชื่อมต่ออินเทอร์เน็ต"
        noInternetDict["vi"] = "Không có kết nối Internet"
        noInternetDict["ru"] = "Нет подключения к Интернету"
        noInternetDict["es"] = "Sin conexión a Internet"
        noInternetDict["fr"] = "Pas de connexion Internet"
        noInternetDict["de"] = "Keine Internetverbindung"
        noInternetDict["pt"] = "Sem conexão à Internet"
        noInternetDict["ar"] = "لا يوجد اتصال بالإنترنت"
        noInternetDict["hi"] = "कोई इंटरनेट कनेक्शन नहीं"
        noInternetDict["tr"] = "İnternet Bağlantısı Yok"
        noInternetDict["it"] = "Nessuna connessione Internet"
        map["No Internet Connection"] = noInternetDict

        // No Network Connection
        var noNetworkDict: [String: String] = [:]
        noNetworkDict["en"] = "No Network Connection"
        noNetworkDict["zh"] = "无网络连接"
        noNetworkDict["ja"] = "ネットワーク接続なし"
        noNetworkDict["ko"] = "네트워크 연결 없음"
        noNetworkDict["th"] = "ไม่มีการเชื่อมต่อเครือข่าย"
        noNetworkDict["vi"] = "Không có kết nối mạng"
        noNetworkDict["ru"] = "Нет сетевого подключения"
        noNetworkDict["es"] = "Sin conexión de red"
        noNetworkDict["fr"] = "Pas de connexion réseau"
        noNetworkDict["de"] = "Keine Netzwerkverbindung"
        noNetworkDict["pt"] = "Sem conexão de rede"
        noNetworkDict["ar"] = "لا يوجد اتصال بالشبكة"
        noNetworkDict["hi"] = "कोई नेटवर्क कनेक्शन नहीं"
        noNetworkDict["tr"] = "Ağ Bağlantısı Yok"
        noNetworkDict["it"] = "Nessuna connessione di rete"
        map["No Network Connection"] = noNetworkDict

        // No network connection. Please check your internet settings.
        var noNetworkCheckDict: [String: String] = [:]
        noNetworkCheckDict["en"] = "No network connection. Please check your internet settings."
        noNetworkCheckDict["zh"] = "无网络连接，请检查网络设置"
        noNetworkCheckDict["ja"] = "ネットワーク接続がありません。インターネット設定を確認してください"
        noNetworkCheckDict["ko"] = "네트워크 연결이 없습니다. 인터넷 설정을 확인하세요"
        noNetworkCheckDict["th"] = "ไม่มีการเชื่อมต่อเครือข่าย กรุณาตรวจสอบการตั้งค่าอินเทอร์เน็ตของคุณ"
        noNetworkCheckDict["vi"] = "Không có kết nối mạng. Vui lòng kiểm tra cài đặt internet của bạn"
        noNetworkCheckDict["ru"] = "Нет сетевого подключения. Пожалуйста, проверьте настройки интернета"
        noNetworkCheckDict["es"] = "No hay conexión de red. Por favor, revise su configuración de internet"
        noNetworkCheckDict["fr"] = "Pas de conexión réseau. Veuillez vérifier vos paramètres internet"
        noNetworkCheckDict["de"] = "Keine Netzwerkverbindung. Bitte überprüfen Sie Ihre Interneteinstellungen"
        noNetworkCheckDict["pt"] = "Sem conexão de rede. Por favor, verifique suas configurações de internet"
        noNetworkCheckDict["ar"] = "لا يوجد اتصال بالشبكة. يرجى التحقق من إعدادات الإنترنت الخاصة بك"
        noNetworkCheckDict["hi"] = "कोई नेटवर्क कनेक्शन नहीं। कृपया अपनी इंटरनेट सेटिंग्स जांचें"
        noNetworkCheckDict["tr"] = "Ağ bağlantısı yok. Lütfen internet ayarlarınızı kontrol edin"
        noNetworkCheckDict["it"] = "Nessuna connessione di rete. Si prega di controllare le impostazioni internet"
        map["No network connection. Please check your internet settings."] = noNetworkCheckDict

        // Cancel
        var cancelDict: [String: String] = [:]
        cancelDict["en"] = "Cancel"
        cancelDict["zh"] = "取消"
        cancelDict["ja"] = "キャンセル"
        cancelDict["ko"] = "취소"
        cancelDict["th"] = "ยกเลิก"
        cancelDict["vi"] = "Hủy"
        cancelDict["ru"] = "Отмена"
        cancelDict["es"] = "Cancelar"
        cancelDict["fr"] = "Annuler"
        cancelDict["de"] = "Abbrechen"
        cancelDict["pt"] = "Cancelar"
        cancelDict["ar"] = "إلغاء"
        cancelDict["hi"] = "रद्द करें"
        cancelDict["tr"] = "İptal"
        cancelDict["it"] = "Annulla"
        map["Cancel"] = cancelDict

        // Open Settings
        var openSettingsDict: [String: String] = [:]
        openSettingsDict["en"] = "Open Settings"
        openSettingsDict["zh"] = "打开设置"
        openSettingsDict["ja"] = "設定を開く"
        openSettingsDict["ko"] = "설정 열기"
        openSettingsDict["th"] = "เปิดการตั้งค่า"
        openSettingsDict["vi"] = "Mở cài đặt"
        openSettingsDict["ru"] = "Открыть настройки"
        openSettingsDict["es"] = "Abrir configuración"
        openSettingsDict["fr"] = "Ouvrir les paramètres"
        openSettingsDict["de"] = "Einstellungen öffnen"
        openSettingsDict["pt"] = "Abrir configurações"
        openSettingsDict["ar"] = "فتح الإعدادات"
        openSettingsDict["hi"] = "सेटिंग्स खोलें"
        openSettingsDict["tr"] = "Ayarları Aç"
        openSettingsDict["it"] = "Apri impostazioni"
        map["Open Settings"] = openSettingsDict

        // The content of the clipboard is not an invitation code.
        var clipboardNotInviteDict: [String: String] = [:]
        clipboardNotInviteDict["en"] = "The content of the clipboard is not an invitation code."
        clipboardNotInviteDict["zh"] = "剪贴板内容不是邀请码"
        clipboardNotInviteDict["ja"] = "クリップボードの内容は招待コードではありません"
        clipboardNotInviteDict["ko"] = "클립보드 내용이 초대 코드가 아닙니다"
        clipboardNotInviteDict["th"] = "เนื้อหาของคลิปบอร์ดไม่ใช่รหัสคำเชิญ"
        clipboardNotInviteDict["vi"] = "Nội dung clipboard không phải là mã mời"
        clipboardNotInviteDict["ru"] = "Содержимое буфера обмена не является кодом приглашения"
        clipboardNotInviteDict["es"] = "El contenido del portapapeles no es un código de invitación"
        clipboardNotInviteDict["fr"] = "Le contenu du presse-papiers n'est pas un code d'invitation"
        clipboardNotInviteDict["de"] = "Der Inhalt der Zwischenablage ist kein Einladungscode"
        clipboardNotInviteDict["pt"] = "O conteúdo da área de transferência não é um código de convite"
        clipboardNotInviteDict["ar"] = "محتوى الحافظة ليس رمز دعوة"
        clipboardNotInviteDict["hi"] = "क्लिपबोर्ड की सामग्री आमंत्रण कोड नहीं है"
        clipboardNotInviteDict["tr"] = "Panodaki içerik bir davet kodu değil"
        clipboardNotInviteDict["it"] = "Il contenuto degli appunti non è un codice di invito"
        map["The content of the clipboard is not an invitation code."] = clipboardNotInviteDict
        
        // "Purchase Failed"
        var purchaseFailedDict: [String: String] = [:]
        purchaseFailedDict["en"] = "Purchase Failed"
        purchaseFailedDict["zh"] = "购买失败"
        purchaseFailedDict["ja"] = "購入に失敗しました"
        purchaseFailedDict["ko"] = "구매 실패"
        purchaseFailedDict["th"] = "การซื้อล้มเหลว"
        purchaseFailedDict["vi"] = "Mua hàng không thành công"
        purchaseFailedDict["ru"] = "Покупка не удалась"
        purchaseFailedDict["es"] = "Compra fallida"
        purchaseFailedDict["fr"] = "Achat échoué"
        purchaseFailedDict["de"] = "Kauf fehlgeschlagen"
        purchaseFailedDict["pt"] = "Compra falhou"
        purchaseFailedDict["ar"] = "فشلت عملية الشراء"
        purchaseFailedDict["hi"] = "खरीदारी विफल"
        purchaseFailedDict["tr"] = "Satın alma başarısız"
        purchaseFailedDict["it"] = "Acquisto fallito"
        map["Purchase Failed"] = purchaseFailedDict
        
        // Ready? Let's go!
        var readyLetsGoDict: [String: String] = [:]
        readyLetsGoDict["en"] = "Ready? Let's go!"
        readyLetsGoDict["zh"] = "准备好了吗？出发！"
        readyLetsGoDict["ja"] = "準備はいい？行こう！"
        readyLetsGoDict["ko"] = "준비됐나요? 출발!"
        readyLetsGoDict["th"] = "พร้อมหรือยัง? ไปกันเลย!"
        readyLetsGoDict["vi"] = "Sẵn sàng chưa? Bắt đầu thôi!"
        readyLetsGoDict["ru"] = "Готовы? Поехали!"
        readyLetsGoDict["es"] = "¿Listo? ¡Vamos!"
        readyLetsGoDict["fr"] = "Prêt ? C'est parti !"
        readyLetsGoDict["de"] = "Bereit? Los geht's!"
        readyLetsGoDict["pt"] = "Pronto? Vamos lá!"
        readyLetsGoDict["ar"] = "!مستعد؟ هيا بنا"
        readyLetsGoDict["hi"] = "तैयार? चलो शुरू करें!"
        readyLetsGoDict["tr"] = "Hazır mısın? Hadi başlayalım!"
        readyLetsGoDict["it"] = "Pronto? Andiamo!"
        map["Ready? Let's go!"] = readyLetsGoDict
        
        return map
    } ()
    
    
    private func ko_setup() {
        let persistedLanguage = ko_getSavedLanguageCode()
        ko_applyLanguageToRuntime(language: persistedLanguage)
    }
    
    /// Apply language to runtime state
    private func ko_applyLanguageToRuntime(language: String) {
        ko_currentLanguageCode = language
    }
    
    public init() {
        ko_setup()
    }
    
    func ko_getDeviceLanguageCode() -> String {
        let preferredResult = ko_extractPreferredLanguage()
        if !preferredResult.isValid {
            return ko_defaultLanguageCode
        }
        
        let parsedCode = ko_parseLanguageComponents(rawLanguage: preferredResult.language)
        let normalizedCode = ko_normalizeChineseVariants(code: parsedCode)
        let validationResult = ko_validateLanguageSupport(code: normalizedCode)
        
        if validationResult {
            return normalizedCode
        }
        
        return ko_defaultLanguageCode
    }
    
    /// Extract preferred language from device
    private func ko_extractPreferredLanguage() -> (isValid: Bool, language: String) {
        let preferredList = Locale.preferredLanguages
        let firstLanguage = preferredList.first
        
        if firstLanguage == nil {
            return (isValid: false, language: "")
        }
        
        return (isValid: true, language: firstLanguage!)
    }
    
    /// Parse language components
    private func ko_parseLanguageComponents(rawLanguage: String) -> String {
        let separator = "-"
        let parts = rawLanguage.components(separatedBy: separator)
        let primaryComponent = parts.first
        
        if primaryComponent == nil {
            return "en"
        }
        
        let languageCode = String(primaryComponent!)
        return languageCode
    }
    
    /// Normalize Chinese variants
    private func ko_normalizeChineseVariants(code: String) -> String {
        var processedCode = code
        
        let traditionalVariant1 = "zh-Hant"
        let traditionalVariant2 = "zh-TW"
        let traditionalVariant3 = "zh-HK"
        
        let isTraditional1 = (processedCode == traditionalVariant1)
        let isTraditional2 = (processedCode == traditionalVariant2)
        let isTraditional3 = (processedCode == traditionalVariant3)
        
        if isTraditional1 {
            processedCode = "zh"
        }
        if isTraditional2 {
            processedCode = "zh"
        }
        if isTraditional3 {
            processedCode = "zh"
        }
        
        return processedCode
    }
    
    /// Validate language support
    private func ko_validateLanguageSupport(code: String) -> Bool {
        let supportedList = ko_validLanguages
        var isSupported = false
        
        for supportedCode in supportedList {
            let matches = (supportedCode == code)
            if matches {
                isSupported = true
                break
            }
        }
        
        return isSupported
    }
    
    func ko_getSavedLanguageCode() -> String {
        let storageResult = ko_retrieveLanguageFromStorage()
        if storageResult.isValid {
            return storageResult.language
        }
        
        let deviceLanguage = ko_getDeviceLanguageCode()
        return deviceLanguage
    }
    
    /// Retrieve language from storage
    private func ko_retrieveLanguageFromStorage() -> (isValid: Bool, language: String) {
        let defaults = UserDefaults.standard
        let storageKey = ko_userDefaultLanguageKey
        let storedValue = defaults.string(forKey: storageKey)
        
        if storedValue == nil {
            return (isValid: false, language: "")
        }
        
        return (isValid: true, language: storedValue!)
    }
    
    func ko_getCurrentLanguageCode() -> String {
        let resolvedLanguage = ko_resolveActiveLanguage()
        return resolvedLanguage
    }
    
    /// Resolve active language
    private func ko_resolveActiveLanguage() -> String {
        let persistedLanguage = ko_getSavedLanguageCode()
        return persistedLanguage
    }
    
    func ko_setLanguageCode(_ languageCode: String) {
        let validationResult = ko_isValidLanguageCode(languageCode)
        if !validationResult {
            return
        }
        
        ko_persistLanguageToStorage(language: languageCode)
        ko_synchronizeStorage()
        ko_updateRuntimeLanguage(language: languageCode)
    }
    
    /// Persist language to storage
    private func ko_persistLanguageToStorage(language: String) {
        let defaults = UserDefaults.standard
        let storageKey = ko_userDefaultLanguageKey
        defaults.set(language, forKey: storageKey)
    }
    
    /// Synchronize storage
    private func ko_synchronizeStorage() {
        let defaults = UserDefaults.standard
        defaults.synchronize()
    }
    
    /// Update runtime language
    private func ko_updateRuntimeLanguage(language: String) {
        ko_currentLanguageCode = language
    }
    
    func ko_resetToDeviceLanguage() {
        let detectedLanguage = ko_detectDeviceLanguage()
        ko_applyLanguageUpdate(language: detectedLanguage)
    }
    
    /// Detect device language
    private func ko_detectDeviceLanguage() -> String {
        let deviceCode = ko_getDeviceLanguageCode()
        return deviceCode
    }
    
    /// Apply language update
    private func ko_applyLanguageUpdate(language: String) {
        ko_setLanguageCode(language)
    }
    
    func ko_localizedText(_ string: String) -> String {
        let activeLanguage = ko_getCurrentLanguageCode()
        let lookupResult = ko_lookupTranslation(key: string, language: activeLanguage)
        
        if lookupResult.isFound {
            return lookupResult.text
        }
        
        let fallbackText = ko_provideFallbackText(originalKey: string)
        return fallbackText
    }
    
    /// Lookup translation
    private func ko_lookupTranslation(key: String, language: String) -> (isFound: Bool, text: String) {
        let translationMap = ko_translations
        let languageDict = translationMap[key]
        
        if languageDict == nil {
            return (isFound: false, text: "")
        }
        
        let translatedValue = languageDict![language]
        
        if translatedValue == nil {
            return (isFound: false, text: "")
        }
        
        return (isFound: true, text: translatedValue!)
    }
    
    /// Provide fallback text
    private func ko_provideFallbackText(originalKey: String) -> String {
        return originalKey
    }
    
    private func ko_isValidLanguageCode(_ code: String) -> Bool {
        let supportedList = ko_validLanguages
        var foundMatch = false
        
        var index = 0
        let totalCount = supportedList.count
        
        while index < totalCount {
            let supportedCode = supportedList[index]
            let isMatch = (supportedCode == code)
            
            if isMatch {
                foundMatch = true
                break
            }
            
            index = index + 1
        }
        
        return foundMatch
    }
    
    func ko_isCurrentLanguage(_ languageCode: String) -> Bool {
        let comparisonResult = ko_compareWithCurrentLanguage(candidate: languageCode)
        return comparisonResult
    }
    
    /// Compare with current language
    private func ko_compareWithCurrentLanguage(candidate: String) -> Bool {
        let activeLanguage = ko_currentLanguageCode
        let isMatching = (activeLanguage == candidate)
        return isMatching
    }
    
    func ko_getSupportedLanguages() -> [String] {
        let languageList = ko_buildSupportedLanguageList()
        return languageList
    }
    
    /// Build supported language list
    private func ko_buildSupportedLanguageList() -> [String] {
        let sourceList = ko_validLanguages
        var resultList: [String] = []
        
        for languageCode in sourceList {
            resultList.append(languageCode)
        }
        
        return resultList
    }
}
