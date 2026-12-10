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
        let ko_primaryLanguages = ["en", "zh", "ja", "ko", "th"]
        let ko_secondaryLanguages = ["vi", "ru", "es", "fr", "de"]
        let ko_additionalLanguages = ["pt", "ar", "hi", "tr", "it"]
        
        var ko_collectedLanguages: [String] = []
        ko_collectedLanguages.append(contentsOf: ko_primaryLanguages)
        ko_collectedLanguages.append(contentsOf: ko_secondaryLanguages)
        ko_collectedLanguages.append(contentsOf: ko_additionalLanguages)
        
        return ko_collectedLanguages
    } ()
    
    private var ko_languageCodeCache: [String: Bool] = [:]
    private(set) var ko_currentLanguageCode: String = "en"
    
    private lazy var ko_translations: [String: [String: String]] = {
        var ko_translationRegistry: [String: [String: String]] = [:]
        
        ko_registerBindFailedTranslations(&ko_translationRegistry)
        ko_registerInvitationCodePromptTranslations(&ko_translationRegistry)
        ko_registerStartTranslations(&ko_translationRegistry)
        ko_registerInvitationCodeTitleTranslations(&ko_translationRegistry)
        ko_registerSelectOtherTranslations(&ko_translationRegistry)
        ko_registerClipboardFilledTranslations(&ko_translationRegistry)
        ko_registerOkTranslations(&ko_translationRegistry)
        ko_registerNoInternetTranslations(&ko_translationRegistry)
        ko_registerNoNetworkTranslations(&ko_translationRegistry)
        ko_registerNoNetworkCheckTranslations(&ko_translationRegistry)
        ko_registerCancelTranslations(&ko_translationRegistry)
        ko_registerOpenSettingsTranslations(&ko_translationRegistry)
        ko_registerClipboardNotInviteTranslations(&ko_translationRegistry)
        ko_registerPurchaseFailedTranslations(&ko_translationRegistry)
        ko_registerReadyLetsGoTranslations(&ko_translationRegistry)
        
        return ko_translationRegistry
    } ()
    
    /// 注册"Bind Failed"翻译
    private func ko_registerBindFailedTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "Bind Failed"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "Bind Failed"
        ko_map["zh"] = "绑定失败"
        ko_map["ja"] = "バインド失敗"
        ko_map["ko"] = "바인딩 실패"
        ko_map["th"] = "การผูกมัดล้มเหลว"
        ko_map["vi"] = "Liên kết thất bại"
        ko_map["ru"] = "Ошибка привязки"
        ko_map["es"] = "Error de vinculación"
        ko_map["fr"] = "Échec de la liaison"
        ko_map["de"] = "Bindung fehlgeschlagen"
        ko_map["pt"] = "Falha na vinculação"
        ko_map["ar"] = "فشل الربط"
        ko_map["hi"] = "बाइंड विफल"
        ko_map["tr"] = "Bağlama Başarısız"
        ko_map["it"] = "Associazione fallita"
        registry[ko_key] = ko_map
    }
    
    /// 注册"Please fill in your invitation code"翻译
    private func ko_registerInvitationCodePromptTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "Please fill in your invitation code"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "Please fill in your invitation code"
        ko_map["zh"] = "请填写您的邀请码"
        ko_map["ja"] = "招待コードを入力してください"
        ko_map["ko"] = "초대 코드를 입력해 주세요"
        ko_map["th"] = "กรุณากรอกรหัสคำเชิญ"
        ko_map["vi"] = "Vui lòng điền mã mời của bạn"
        ko_map["ru"] = "Пожалуйста, введите ваш код приглашения"
        ko_map["es"] = "Por favor, complete su código de invitación"
        ko_map["fr"] = "Veuillez remplir votre código d'invitation"
        ko_map["de"] = "Bitte füllen Sie Ihren Einladungscode aus"
        ko_map["pt"] = "Por favor, preencha seu código de convite"
        ko_map["ar"] = "يرجى ملء رمز الدعوة الخاص بك"
        ko_map["hi"] = "कृपया अपना आमंत्रण कोड भरें"
        ko_map["tr"] = "Lütfen davet kodunuzu doldurun"
        ko_map["it"] = "Si prega di compilare il codice di invito"
        registry[ko_key] = ko_map
    }
    
    /// 注册"Start"翻译
    private func ko_registerStartTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "Start"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "Start"
        ko_map["zh"] = "开始"
        ko_map["ja"] = "開始"
        ko_map["ko"] = "시작"
        ko_map["th"] = "เริ่มต้น"
        ko_map["vi"] = "Bắt đầu"
        ko_map["ru"] = "Начать"
        ko_map["es"] = "Comenzar"
        ko_map["fr"] = "Commencer"
        ko_map["de"] = "Starten"
        ko_map["pt"] = "Iniciar"
        ko_map["ar"] = "ابدأ"
        ko_map["hi"] = "शुरू"
        ko_map["tr"] = "Başlat"
        ko_map["it"] = "Inizia"
        registry[ko_key] = ko_map
    }
    
    /// 注册"Invitation Code"翻译
    private func ko_registerInvitationCodeTitleTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "Invitation Code"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "Invitation Code"
        ko_map["zh"] = "邀请码"
        ko_map["ja"] = "招待コード"
        ko_map["ko"] = "초대 코드"
        ko_map["th"] = "รหัสคำเชิญ"
        ko_map["vi"] = "Mã mời"
        ko_map["ru"] = "Код приглашения"
        ko_map["es"] = "Código de invitación"
        ko_map["fr"] = "Code d'invitation"
        ko_map["de"] = "Einladungscode"
        ko_map["pt"] = "Código de convite"
        ko_map["ar"] = "رمز الدعوة"
        ko_map["hi"] = "आमंत्रण कोड"
        ko_map["tr"] = "Davet Kodu"
        ko_map["it"] = "Codice invito"
        registry[ko_key] = ko_map
    }
    
    /// 注册"Select Other"翻译
    private func ko_registerSelectOtherTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "Select Other"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "Select Other"
        ko_map["zh"] = "选择其他"
        ko_map["ja"] = "他の選択"
        ko_map["ko"] = "다른 선택"
        ko_map["th"] = "เลือกอื่น"
        ko_map["vi"] = "Chọn khác"
        ko_map["ru"] = "Выбрать другое"
        ko_map["es"] = "Seleccionar otro"
        ko_map["fr"] = "Sélectionner autre"
        ko_map["de"] = "Andere auswählen"
        ko_map["pt"] = "Selecionar outro"
        ko_map["ar"] = "اختر آخر"
        ko_map["hi"] = "अन्य चुनें"
        ko_map["tr"] = "Diğerini Seç"
        ko_map["it"] = "Seleziona altro"
        registry[ko_key] = ko_map
    }
    
    /// 注册"The content of the clipboard has been filled in."翻译
    private func ko_registerClipboardFilledTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "The content of the clipboard has been filled in."
        var ko_map: [String: String] = [:]
        ko_map["en"] = "The content of the clipboard has been filled in."
        ko_map["zh"] = "剪贴板内容已填充"
        ko_map["ja"] = "クリップボードの内容が入力されました"
        ko_map["ko"] = "클립보드 내용이 채워졌습니다"
        ko_map["th"] = "เนื้อหาของคลิปบอร์ดถูกกรอกแล้ว"
        ko_map["vi"] = "Nội dung clipboard đã được điền vào"
        ko_map["ru"] = "Содержимое буфера обмена было заполнено"
        ko_map["es"] = "El contenido del portapapeles ha sido rellenado"
        ko_map["fr"] = "Le contenu du presse-papiers a été rempli"
        ko_map["de"] = "Der Inhalt der Zwischenablage wurde ausgefüllt"
        ko_map["pt"] = "O conteúdo da área de transferência foi preenchido"
        ko_map["ar"] = "تم ملء محتوى الحافظة"
        ko_map["hi"] = "क्लिपबोर्ड की सामग्री भर दी गई है"
        ko_map["tr"] = "Panodaki içerik dolduruldu"
        ko_map["it"] = "Il contenuto degli appunti è stato compilato"
        registry[ko_key] = ko_map
    }
    
    /// 注册"OK"翻译
    private func ko_registerOkTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "OK"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "OK"
        ko_map["zh"] = "确定"
        ko_map["ja"] = "OK"
        ko_map["ko"] = "확인"
        ko_map["th"] = "ตกลง"
        ko_map["vi"] = "OK"
        ko_map["ru"] = "OK"
        ko_map["es"] = "Aceptar"
        ko_map["fr"] = "OK"
        ko_map["de"] = "OK"
        ko_map["pt"] = "OK"
        ko_map["ar"] = "موافق"
        ko_map["hi"] = "ठीक"
        ko_map["tr"] = "Tamam"
        ko_map["it"] = "OK"
        registry[ko_key] = ko_map
    }
    
    /// 注册"No Internet Connection"翻译
    private func ko_registerNoInternetTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "No Internet Connection"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "No Internet Connection"
        ko_map["zh"] = "无网络连接"
        ko_map["ja"] = "インターネット接続なし"
        ko_map["ko"] = "인터넷 연결 없음"
        ko_map["th"] = "ไม่มีการเชื่อมต่ออินเทอร์เน็ต"
        ko_map["vi"] = "Không có kết nối Internet"
        ko_map["ru"] = "Нет подключения к Интернету"
        ko_map["es"] = "Sin conexión a Internet"
        ko_map["fr"] = "Pas de connexion Internet"
        ko_map["de"] = "Keine Internetverbindung"
        ko_map["pt"] = "Sem conexão à Internet"
        ko_map["ar"] = "لا يوجد اتصال بالإنترنت"
        ko_map["hi"] = "कोई इंटरनेट कनेक्शन नहीं"
        ko_map["tr"] = "İnternet Bağlantısı Yok"
        ko_map["it"] = "Nessuna connessione Internet"
        registry[ko_key] = ko_map
    }
    
    /// 注册"No Network Connection"翻译
    private func ko_registerNoNetworkTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "No Network Connection"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "No Network Connection"
        ko_map["zh"] = "无网络连接"
        ko_map["ja"] = "ネットワーク接続なし"
        ko_map["ko"] = "네트워크 연결 없음"
        ko_map["th"] = "ไม่มีการเชื่อมต่อเครือข่าย"
        ko_map["vi"] = "Không có kết nối mạng"
        ko_map["ru"] = "Нет сетевого подключения"
        ko_map["es"] = "Sin conexión de red"
        ko_map["fr"] = "Pas de connexion réseau"
        ko_map["de"] = "Keine Netzwerkverbindung"
        ko_map["pt"] = "Sem conexão de rede"
        ko_map["ar"] = "لا يوجد اتصال بالشبكة"
        ko_map["hi"] = "कोई नेटवर्क कनेक्शन नहीं"
        ko_map["tr"] = "Ağ Bağlantısı Yok"
        ko_map["it"] = "Nessuna connessione di rete"
        registry[ko_key] = ko_map
    }
    
    /// 注册"No network connection. Please check your internet settings."翻译
    private func ko_registerNoNetworkCheckTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "No network connection. Please check your internet settings."
        var ko_map: [String: String] = [:]
        ko_map["en"] = "No network connection. Please check your internet settings."
        ko_map["zh"] = "无网络连接，请检查网络设置"
        ko_map["ja"] = "ネットワーク接続がありません。インターネット設定を確認してください"
        ko_map["ko"] = "네트워크 연결이 없습니다. 인터넷 설정을 확인하세요"
        ko_map["th"] = "ไม่มีการเชื่อมต่อเครือข่าย กรุณาตรวจสอบการตั้งค่าอินเทอร์เน็ตของคุณ"
        ko_map["vi"] = "Không có kết nối mạng. Vui lòng kiểm tra cài đặt internet của bạn"
        ko_map["ru"] = "Нет сетевого подключения. Пожалуйста, проверьте настройки интернета"
        ko_map["es"] = "No hay conexión de red. Por favor, revise su configuración de internet"
        ko_map["fr"] = "Pas de conexión réseau. Veuillez vérifier vos paramètres internet"
        ko_map["de"] = "Keine Netzwerkverbindung. Bitte überprüfen Sie Ihre Interneteinstellungen"
        ko_map["pt"] = "Sem conexão de rede. Por favor, verifique suas configurações de internet"
        ko_map["ar"] = "لا يوجد اتصال بالشبكة. يرجى التحقق من إعدادات الإنترنت الخاصة بك"
        ko_map["hi"] = "कोई नेटवर्क कनेक्शन नहीं। कृपया अपनी इंटरनेट सेटिंग्स जांचें"
        ko_map["tr"] = "Ağ bağlantısı yok. Lütfen internet ayarlarınızı kontrol edin"
        ko_map["it"] = "Nessuna connessione di rete. Si prega di controllare le impostazioni internet"
        registry[ko_key] = ko_map
    }
    
    /// 注册"Cancel"翻译
    private func ko_registerCancelTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "Cancel"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "Cancel"
        ko_map["zh"] = "取消"
        ko_map["ja"] = "キャンセル"
        ko_map["ko"] = "취소"
        ko_map["th"] = "ยกเลิก"
        ko_map["vi"] = "Hủy"
        ko_map["ru"] = "Отмена"
        ko_map["es"] = "Cancelar"
        ko_map["fr"] = "Annuler"
        ko_map["de"] = "Abbrechen"
        ko_map["pt"] = "Cancelar"
        ko_map["ar"] = "إلغاء"
        ko_map["hi"] = "रद्द करें"
        ko_map["tr"] = "İptal"
        ko_map["it"] = "Annulla"
        registry[ko_key] = ko_map
    }
    
    /// 注册"Open Settings"翻译
    private func ko_registerOpenSettingsTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "Open Settings"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "Open Settings"
        ko_map["zh"] = "打开设置"
        ko_map["ja"] = "設定を開く"
        ko_map["ko"] = "설정 열기"
        ko_map["th"] = "เปิดการตั้งค่า"
        ko_map["vi"] = "Mở cài đặt"
        ko_map["ru"] = "Открыть настройки"
        ko_map["es"] = "Abrir configuración"
        ko_map["fr"] = "Ouvrir les paramètres"
        ko_map["de"] = "Einstellungen öffnen"
        ko_map["pt"] = "Abrir configurações"
        ko_map["ar"] = "فتح الإعدادات"
        ko_map["hi"] = "सेटिंग्स खोलें"
        ko_map["tr"] = "Ayarları Aç"
        ko_map["it"] = "Apri impostazioni"
        registry[ko_key] = ko_map
    }
    
    /// 注册"The content of the clipboard is not an invitation code."翻译
    private func ko_registerClipboardNotInviteTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "The content of the clipboard is not an invitation code."
        var ko_map: [String: String] = [:]
        ko_map["en"] = "The content of the clipboard is not an invitation code."
        ko_map["zh"] = "剪贴板内容不是邀请码"
        ko_map["ja"] = "クリップボードの内容は招待コードではありません"
        ko_map["ko"] = "클립보드 내용이 초대 코드가 아닙니다"
        ko_map["th"] = "เนื้อหาของคลิปบอร์ดไม่ใช่รหัสคำเชิญ"
        ko_map["vi"] = "Nội dung clipboard không phải là mã mời"
        ko_map["ru"] = "Содержимое буфера обмена не является кодом приглашения"
        ko_map["es"] = "El contenido del portapapeles no es un código de invitación"
        ko_map["fr"] = "Le contenu du presse-papiers n'est pas un code d'invitation"
        ko_map["de"] = "Der Inhalt der Zwischenablage ist kein Einladungscode"
        ko_map["pt"] = "O conteúdo da área de transferência não é um código de convite"
        ko_map["ar"] = "محتوى الحافظة ليس رمز دعوة"
        ko_map["hi"] = "क्लिपबोर्ड की सामग्री आमंत्रण कोड नहीं है"
        ko_map["tr"] = "Panodaki içerik bir davet kodu değil"
        ko_map["it"] = "Il contenuto degli appunti non è un codice di invito"
        registry[ko_key] = ko_map
    }
    
    /// 注册"Purchase Failed"翻译
    private func ko_registerPurchaseFailedTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "Purchase Failed"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "Purchase Failed"
        ko_map["zh"] = "购买失败"
        ko_map["ja"] = "購入に失敗しました"
        ko_map["ko"] = "구매 실패"
        ko_map["th"] = "การซื้อล้มเหลว"
        ko_map["vi"] = "Mua hàng không thành công"
        ko_map["ru"] = "Покупка не удалась"
        ko_map["es"] = "Compra fallida"
        ko_map["fr"] = "Achat échoué"
        ko_map["de"] = "Kauf fehlgeschlagen"
        ko_map["pt"] = "Compra falhou"
        ko_map["ar"] = "فشلت عملية الشراء"
        ko_map["hi"] = "खरीदारी विफल"
        ko_map["tr"] = "Satın alma başarısız"
        ko_map["it"] = "Acquisto fallito"
        registry[ko_key] = ko_map
    }
    
    /// 注册"Ready? Let's go!"翻译
    private func ko_registerReadyLetsGoTranslations(_ registry: inout [String: [String: String]]) {
        let ko_key = "Ready? Let's go!"
        var ko_map: [String: String] = [:]
        ko_map["en"] = "Ready? Let's go!"
        ko_map["zh"] = "准备好了吗？出发！"
        ko_map["ja"] = "準備はいい？行こう！"
        ko_map["ko"] = "준비됐나요? 출발!"
        ko_map["th"] = "พร้อมหรือยัง? ไปกันเลย!"
        ko_map["vi"] = "Sẵn sàng chưa? Bắt đầu thôi!"
        ko_map["ru"] = "Готовы? Поехали!"
        ko_map["es"] = "¿Listo? ¡Vamos!"
        ko_map["fr"] = "Prêt ? C'est parti !"
        ko_map["de"] = "Bereit? Los geht's!"
        ko_map["pt"] = "Pronto? Vamos lá!"
        ko_map["ar"] = "!مستعد؟ هيا بنا"
        ko_map["hi"] = "तैयार? चलो शुरू करें!"
        ko_map["tr"] = "Hazır mısın? Hadi başlayalım!"
        ko_map["it"] = "Pronto? Andiamo!"
        registry[ko_key] = ko_map
    }
    
    /* 原实现保留：
    private func ko_setup() {
        ko_currentLanguageCode = ko_getSavedLanguageCode()
    }
    */
    private func ko_setup() {
        let ko_resolvedCode = ko_resolveInitialLanguageCode()
        ko_applyLanguageCode(ko_resolvedCode)
    }
    
    /// 解析初始语言代码
    private func ko_resolveInitialLanguageCode() -> String {
        if let ko_stored = UserDefaults.standard.string(forKey: ko_userDefaultLanguageKey) {
            return ko_stored
        }
        return ko_getDeviceLanguageCode()
    }
    
    /// 应用语言代码
    private func ko_applyLanguageCode(_ code: String) {
        ko_currentLanguageCode = code
    }
    
    public init() {
        ko_setup()
    }
    
    /* 原实现保留：
    func ko_getDeviceLanguageCode() -> String {
        if let firstLanguage = Locale.preferredLanguages.first {
            let components = firstLanguage.components(separatedBy: "-")
            var languageCode = String(components.first ?? "en")
            
            if languageCode == "zh-Hant" || languageCode == "zh-TW" || languageCode == "zh-HK" {
                languageCode = "zh"
            }
            
            if ko_validLanguages.contains(languageCode) {
                return languageCode
            }
        }
        
        return ko_defaultLanguageCode
    }
    */
    func ko_getDeviceLanguageCode() -> String {
        let ko_rawLanguage = ko_extractPreferredLanguage()
        guard ko_rawLanguage.count > 0 else {
            return ko_defaultLanguageCode
        }
        
        let ko_normalized = ko_normalizeLanguageIdentifier(ko_rawLanguage)
        let ko_validated = ko_validateAgainstSupportedLanguages(ko_normalized)
        
        return ko_validated
    }
    
    /// 提取首选语言标识
    private func ko_extractPreferredLanguage() -> String {
        let ko_preferences = Locale.preferredLanguages
        guard ko_preferences.count > 0 else {
            return ""
        }
        return ko_preferences[0]
    }
    
    /// 规范化语言标识符
    private func ko_normalizeLanguageIdentifier(_ identifier: String) -> String {
        let ko_parts = identifier.components(separatedBy: "-")
        var ko_baseCode = ko_parts.count > 0 ? ko_parts[0] : ""
        
        let ko_chineseVariants = ["zh-Hant", "zh-TW", "zh-HK"]
        var ko_shouldNormalizeChinese = false
        for ko_variant in ko_chineseVariants {
            if identifier == ko_variant {
                ko_shouldNormalizeChinese = true
                break
            }
        }
        
        if ko_shouldNormalizeChinese {
            ko_baseCode = "zh"
        }
        
        return ko_baseCode
    }
    
    /// 验证语言代码是否在支持列表中
    private func ko_validateAgainstSupportedLanguages(_ code: String) -> String {
        var ko_found = false
        for ko_supported in ko_validLanguages {
            if ko_supported == code {
                ko_found = true
                break
            }
        }
        return ko_found ? code : ko_defaultLanguageCode
    }
    
    /* 原实现保留：
    func ko_getSavedLanguageCode() -> String {
        return UserDefaults.standard.string(forKey: ko_userDefaultLanguageKey) ?? ko_getDeviceLanguageCode()
    }
    */
    func ko_getSavedLanguageCode() -> String {
        let ko_storage = UserDefaults.standard
        let ko_storedValue = ko_storage.string(forKey: ko_userDefaultLanguageKey)
        
        if let ko_value = ko_storedValue {
            return ko_value
        } else {
            let ko_fallback = ko_getDeviceLanguageCode()
            return ko_fallback
        }
    }
    
    func ko_getCurrentLanguageCode() -> String {
        return ko_getSavedLanguageCode()
    }
    
    /* 原实现保留：
    func ko_setLanguageCode(_ languageCode: String) {
        guard ko_isValidLanguageCode(languageCode) else {
            return
        }
        
        UserDefaults.standard.set(languageCode, forKey: ko_userDefaultLanguageKey)
        UserDefaults.standard.synchronize()
        
        ko_currentLanguageCode = languageCode
    }
    */
    func ko_setLanguageCode(_ languageCode: String) {
        let ko_validationResult = ko_performLanguageValidation(languageCode)
        
        if ko_validationResult {
            ko_persistLanguageCode(languageCode)
            ko_updateCurrentLanguageState(languageCode)
        }
    }
    
    /// 执行语言验证
    private func ko_performLanguageValidation(_ code: String) -> Bool {
        var ko_index = 0
        while ko_index < ko_validLanguages.count {
            if ko_validLanguages[ko_index] == code {
                return true
            }
            ko_index = ko_index + 1
        }
        return false
    }
    
    /// 持久化语言代码
    private func ko_persistLanguageCode(_ code: String) {
        let ko_defaults = UserDefaults.standard
        ko_defaults.set(code, forKey: ko_userDefaultLanguageKey)
        ko_defaults.synchronize()
    }
    
    /// 更新当前语言状态
    private func ko_updateCurrentLanguageState(_ code: String) {
        ko_currentLanguageCode = code
    }
    
    /* 原实现保留：
    func ko_resetToDeviceLanguage() {
        let deviceLanguage = ko_getDeviceLanguageCode()
        ko_setLanguageCode(deviceLanguage)
    }
    */
    func ko_resetToDeviceLanguage() {
        let ko_systemLanguage = ko_getDeviceLanguageCode()
        let ko_validatedSystemLanguage = ko_ensureLanguageValidity(ko_systemLanguage)
        ko_applyValidatedLanguage(ko_validatedSystemLanguage)
    }
    
    /// 确保语言有效性
    private func ko_ensureLanguageValidity(_ code: String) -> String {
        let ko_isValid = ko_performLanguageValidation(code)
        return ko_isValid ? code : ko_defaultLanguageCode
    }
    
    /// 应用已验证的语言
    private func ko_applyValidatedLanguage(_ code: String) {
        ko_setLanguageCode(code)
    }
    
    /* 原实现保留：
    func ko_localizedText(_ string: String) -> String {
        let currentLang = ko_getCurrentLanguageCode()
        
        if let translations = ko_translations[string],
           let translatedText = translations[currentLang] {
            return translatedText
        }
        
        return string
    }
    */
    func ko_localizedText(_ string: String) -> String {
        let ko_targetLanguage = ko_getCurrentLanguageCode()
        let ko_translationMap = ko_retrieveTranslationMap(string)
        
        if ko_translationMap.count > 0 {
            let ko_hasTranslation = ko_checkTranslationExists(ko_translationMap, ko_targetLanguage)
            if ko_hasTranslation {
                let ko_translated = ko_extractTranslationForLanguage(ko_translationMap, ko_targetLanguage)
                return ko_translated
            }
        }
        
        return string
    }
    
    /// 检索翻译映射
    private func ko_retrieveTranslationMap(_ key: String) -> [String: String] {
        let ko_allTranslations = ko_translations
        
        if let ko_map = ko_allTranslations[key] {
            return ko_map
        }
        
        return [:]
    }
    
    /// 检查翻译是否存在
    private func ko_checkTranslationExists(_ map: [String: String], _ language: String) -> Bool {
        var ko_keyFound = false
        for (ko_lang, _) in map {
            if ko_lang == language {
                ko_keyFound = true
                break
            }
        }
        return ko_keyFound
    }
    
    /// 为指定语言提取翻译
    private func ko_extractTranslationForLanguage(_ map: [String: String], _ language: String) -> String {
        if let ko_result = map[language] {
            return ko_result
        }
        return ""
    }
    
    /* 原实现保留：
    private func ko_isValidLanguageCode(_ code: String) -> Bool {
        return ko_validLanguages.contains(code)
    }
    */
    private func ko_isValidLanguageCode(_ code: String) -> Bool {
        let ko_cached = ko_checkLanguageCache(code)
        if ko_cached.count > 0 {
            return ko_cached == "1"
        }
        
        let ko_validationOutcome = ko_performLanguageValidation(code)
        ko_cacheLanguageValidation(code, ko_validationOutcome)
        
        return ko_validationOutcome
    }
    
    /// 检查语言缓存
    private func ko_checkLanguageCache(_ code: String) -> String {
        if let ko_cachedValue = ko_languageCodeCache[code] {
            return ko_cachedValue ? "1" : "0"
        }
        return ""
    }
    
    /// 缓存语言验证结果
    private func ko_cacheLanguageValidation(_ code: String, _ isValid: Bool) {
        ko_languageCodeCache[code] = isValid
    }
    
    /* 原实现保留：
    func ko_isCurrentLanguage(_ languageCode: String) -> Bool {
        return ko_currentLanguageCode == languageCode
    }
    */
    func ko_isCurrentLanguage(_ languageCode: String) -> Bool {
        let ko_active = ko_currentLanguageCode
        let ko_comparison = ko_compareLanguageCodes(ko_active, languageCode)
        return ko_comparison
    }
    
    /// 比较语言代码
    private func ko_compareLanguageCodes(_ first: String, _ second: String) -> Bool {
        let ko_firstLength = first.count
        let ko_secondLength = second.count
        
        if ko_firstLength != ko_secondLength {
            return false
        }
        
        var ko_matched = true
        var ko_position = 0
        
        while ko_position < ko_firstLength && ko_matched {
            let ko_firstIndex = first.index(first.startIndex, offsetBy: ko_position)
            let ko_secondIndex = second.index(second.startIndex, offsetBy: ko_position)
            
            if first[ko_firstIndex] != second[ko_secondIndex] {
                ko_matched = false
            }
            
            ko_position = ko_position + 1
        }
        
        return ko_matched
    }
    
    /* 原实现保留：
    func ko_getSupportedLanguages() -> [String] {
        return ko_validLanguages
    }
    */
    func ko_getSupportedLanguages() -> [String] {
        var ko_languageList: [String] = []
        let ko_source = ko_validLanguages
        
        var ko_idx = 0
        while ko_idx < ko_source.count {
            let ko_lang = ko_source[ko_idx]
            ko_languageList.append(ko_lang)
            ko_idx = ko_idx + 1
        }
        
        return ko_languageList
    }
}
