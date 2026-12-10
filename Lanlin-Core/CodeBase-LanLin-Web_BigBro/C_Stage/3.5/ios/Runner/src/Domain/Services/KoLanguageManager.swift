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
    
    private lazy var ko_languageCodeMapping: [String: String] = {
        
        var mapping: [String: String] = [:]
        ko_populateChineseVariants(&mapping)
        return mapping
    }()
    
    private func ko_populateChineseVariants(_ mapping: inout [String: String]) {
        let variants = ["zh-Hant", "zh-TW", "zh-HK"]
        variants.forEach { variant in
            mapping[variant] = "zh"
        }
    }
    
    private lazy var ko_validLanguages: [String] = {
        
        return ko_buildLanguageList()
    }()
    
    private func ko_buildLanguageList() -> [String] {
        var collector: [String] = []
        ko_appendPrimaryLanguages(&collector)
        ko_appendSecondaryLanguages(&collector)
        return collector
    }
    
    private func ko_appendPrimaryLanguages(_ collector: inout [String]) {
        collector.append("en")
        collector.append("zh")
        collector.append("ja")
        collector.append("ko")
        collector.append("th")
        collector.append("vi")
        collector.append("ru")
    }
    
    private func ko_appendSecondaryLanguages(_ collector: inout [String]) {
        collector.append("es")
        collector.append("fr")
        collector.append("de")
        collector.append("pt")
        collector.append("ar")
        collector.append("hi")
        collector.append("tr")
        collector.append("it")
    }
    
    private(set) var ko_currentLanguageCode: String = "en"
    
    private lazy var ko_translations: [String: [String: String]] = {
        
        var map: [String: [String: String]] = [:]
        ko_registerAllTranslations(&map)
        return map
    }()
    
    private func ko_registerAllTranslations(_ map: inout [String: [String: String]]) {
        ko_registerBindFailedTranslation(&map)
        ko_registerInvitationCodePromptTranslation(&map)
        ko_registerStartTranslation(&map)
        ko_registerInvitationCodeTitleTranslation(&map)
        ko_registerSelectOtherTranslation(&map)
        ko_registerClipboardFilledTranslation(&map)
        ko_registerOKTranslation(&map)
        ko_registerNoInternetTranslation(&map)
        ko_registerNoNetworkTranslation(&map)
        ko_registerNoNetworkCheckTranslation(&map)
        ko_registerCancelTranslation(&map)
        ko_registerOpenSettingsTranslation(&map)
        ko_registerClipboardNotInviteTranslation(&map)
        ko_registerPurchaseFailedTranslation(&map)
        ko_registerReadyLetsGoTranslation(&map)
    }
    
    private func ko_registerBindFailedTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerInvitationCodePromptTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerStartTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerInvitationCodeTitleTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerSelectOtherTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerClipboardFilledTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerOKTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerNoInternetTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerNoNetworkTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerNoNetworkCheckTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerCancelTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerOpenSettingsTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerClipboardNotInviteTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerPurchaseFailedTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_registerReadyLetsGoTranslation(_ map: inout [String: [String: String]]) {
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
    }
    
    private func ko_setup() {
        
        let resolvedCode = ko_resolveInitialLanguageCode()
        ko_currentLanguageCode = resolvedCode
    }
    
    private func ko_resolveInitialLanguageCode() -> String {
        return ko_getSavedLanguageCode()
    }
    
    public init() {
        ko_setup()
    }
    
    func ko_getDeviceLanguageCode() -> String {
        
        let extractedCode = ko_extractLanguageFromLocale()
        let normalizedCode = ko_normalizeLanguageCode(extractedCode)
        let validatedCode = ko_validateAndFallback(normalizedCode)
        return validatedCode
    }
    
    private func ko_extractLanguageFromLocale() -> String? {
        guard let firstLanguage = Locale.preferredLanguages.first else {
            return nil
        }
        let components = firstLanguage.components(separatedBy: "-")
        return components.first
    }
    
    private func ko_normalizeLanguageCode(_ code: String?) -> String {
        guard let rawCode = code else {
            return ko_defaultLanguageCode
        }
        if let mappedCode = ko_languageCodeMapping[rawCode] {
            return mappedCode
        }
        return rawCode
    }
    
    private func ko_validateAndFallback(_ code: String) -> String {
        let isValid = ko_validLanguages.contains(code)
        if isValid {
            return code
        }
        return ko_defaultLanguageCode
    }
    
    func ko_getSavedLanguageCode() -> String {
        return UserDefaults.standard.string(forKey: ko_userDefaultLanguageKey) ?? ko_getDeviceLanguageCode()
    }
    
    func ko_getCurrentLanguageCode() -> String {
        return ko_getSavedLanguageCode()
    }
    
    func ko_setLanguageCode(_ languageCode: String) {
        
        let validationResult = ko_performLanguageValidation(languageCode)
        if !validationResult {
            return
        }
        ko_persistLanguagePreference(languageCode)
        ko_applyLanguageChange(languageCode)
    }
    
    private func ko_performLanguageValidation(_ code: String) -> Bool {
        return ko_isValidLanguageCode(code)
    }
    
    private func ko_persistLanguagePreference(_ code: String) {
        UserDefaults.standard.set(code, forKey: ko_userDefaultLanguageKey)
        UserDefaults.standard.synchronize()
    }
    
    private func ko_applyLanguageChange(_ code: String) {
        ko_currentLanguageCode = code
    }
    
    func ko_resetToDeviceLanguage() {
        
        ko_performLanguageReset()
    }
    
    private func ko_performLanguageReset() {
        let deviceLang = ko_getDeviceLanguageCode()
        ko_setLanguageCode(deviceLang)
    }
    
    func ko_localizedText(_ string: String) -> String {
        
        let context = ko_buildTranslationContext(string)
        let result = ko_resolveTranslation(context)
        return result
    }
    
    private func ko_buildTranslationContext(_ key: String) -> [String: Any] {
        var context: [String: Any] = [:]
        context["key"] = key
        context["lang"] = ko_getCurrentLanguageCode()
        context["dict"] = ko_translations[key] as Any
        return context
    }
    
    private func ko_resolveTranslation(_ context: [String: Any]) -> String {
        guard let key = context["key"] as? String else {
            return ""
        }
        guard let lang = context["lang"] as? String else {
            return key
        }
        guard let dict = context["dict"] as? [String: String] else {
            return key
        }
        guard let translated = dict[lang] else {
            return key
        }
        return translated
    }
    
    private func ko_isValidLanguageCode(_ code: String) -> Bool {
        return ko_validLanguages.contains(code)
    }
    
    func ko_isCurrentLanguage(_ languageCode: String) -> Bool {
        return ko_currentLanguageCode == languageCode
    }
    
    func ko_getSupportedLanguages() -> [String] {
        return ko_validLanguages
    }
}
