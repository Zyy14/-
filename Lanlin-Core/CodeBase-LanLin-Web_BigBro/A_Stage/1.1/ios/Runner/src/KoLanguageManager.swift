//
//  KoLanguageManager.swift
//  Runner
//
//  Created by apple on 2025/11/19.
//

import Foundation

class KoLanguageManager {
    
    static let `default` = KoLanguageManager()
    
    private let ko_userDefaultLanguageKey = "AppLanguageCode"
    private let ko_defaultLanguageCode = "en"
    
    private lazy var ko_validLanguages: [String] = {
        var list: [String] = []
        list.append("hi")
        list.append("pt")
        list.append("en")
        list.append("de")
        list.append("tr")
        list.append("zh")
        list.append("vi")
        list.append("ar")
        list.append("ja")
        list.append("it")
        list.append("es")
        list.append("ko")
        list.append("ru")
        list.append("fr")
        list.append("th")
        return list
    } ()
    
    private(set) var ko_currentLanguageCode: String = "en"
    private var ko_currentTranslations: [String: String] = [:]
    
    private lazy var ko_translations: [String: [String: String]] = {
        var map: [String: [String: String]] = [:]

        // Bind Failed
        var bindFailedDict: [String: String] = [:]
        bindFailedDict["tr"] = "Bağlama Başarısız"
        bindFailedDict["de"] = "Bindung fehlgeschlagen"
        bindFailedDict["hi"] = "बाइंड विफल"
        bindFailedDict["pt"] = "Falha na vinculação"
        bindFailedDict["zh"] = "绑定失败"
        bindFailedDict["ja"] = "バインド失敗"
        bindFailedDict["ar"] = "فشل الربط"
        bindFailedDict["vi"] = "Liên kết thất bại"
        bindFailedDict["en"] = "Bind Failed"
        bindFailedDict["it"] = "Associazione fallita"
        bindFailedDict["ru"] = "Ошибка привязки"
        bindFailedDict["ko"] = "바인딩 실패"
        bindFailedDict["es"] = "Error de vinculación"
        bindFailedDict["fr"] = "Échec de la liaison"
        bindFailedDict["th"] = "การผูกมัดล้มเหลว"
        // map["Bind Failed"] = bindFailedDict

        // Please fill in your invitation code
        var invitationCodeDict: [String: String] = [:]
        invitationCodeDict["it"] = "Si prega di compilare il codice di invito"
        invitationCodeDict["fr"] = "Veuillez remplir votre código d'invitation"
        invitationCodeDict["ar"] = "يرجى ملء رمز الدعوة الخاص بك"
        invitationCodeDict["en"] = "Please fill in your invitation code"
        invitationCodeDict["ru"] = "Пожалуйста, введите ваш код приглашения"
        invitationCodeDict["de"] = "Bitte füllen Sie Ihren Einladungscode aus"
        invitationCodeDict["ko"] = "초대 코드를 입력해 주세요"
        invitationCodeDict["zh"] = "请填写您的邀请码"
        invitationCodeDict["tr"] = "Lütfen davet kodunuzu doldurun"
        invitationCodeDict["vi"] = "Vui lòng điền mã mời của bạn"
        invitationCodeDict["hi"] = "कृपया अपना आमंत्रण कोड भरें"
        invitationCodeDict["pt"] = "Por favor, preencha seu código de convite"
        invitationCodeDict["th"] = "กรุณากรอกรหัสคำเชิญ"
        invitationCodeDict["ja"] = "招待コードを入力してください"
        invitationCodeDict["es"] = "Por favor, complete su código de invitación"
        // map["Please fill in your invitation code"] = invitationCodeDict

        // Start
        var startDict: [String: String] = [:]
        startDict["pt"] = "Iniciar"
        startDict["hi"] = "शुरू"
        startDict["de"] = "Starten"
        startDict["ja"] = "開始"
        startDict["en"] = "Start"
        startDict["ar"] = "ابدأ"
        startDict["es"] = "Comenzar"
        startDict["zh"] = "开始"
        startDict["it"] = "Inizia"
        startDict["vi"] = "Bắt đầu"
        startDict["ru"] = "Начать"
        startDict["tr"] = "Başlat"
        startDict["fr"] = "Commencer"
        startDict["ko"] = "시작"
        startDict["th"] = "เริ่มต้น"
        // map["Start"] = startDict

        // Invitation Code
        var invitationCodeTitleDict: [String: String] = [:]
        invitationCodeTitleDict["tr"] = "Davet Kodu"
        invitationCodeTitleDict["vi"] = "Mã mời"
        invitationCodeTitleDict["ar"] = "رمز الدعوة"
        invitationCodeTitleDict["de"] = "Einladungscode"
        invitationCodeTitleDict["zh"] = "邀请码"
        invitationCodeTitleDict["en"] = "Invitation Code"
        invitationCodeTitleDict["hi"] = "आमंत्रण कोड"
        invitationCodeTitleDict["ja"] = "招待コード"
        invitationCodeTitleDict["it"] = "Codice invito"
        invitationCodeTitleDict["ru"] = "Код приглашения"
        invitationCodeTitleDict["ko"] = "초대 코드"
        invitationCodeTitleDict["pt"] = "Código de convite"
        invitationCodeTitleDict["es"] = "Código de invitación"
        invitationCodeTitleDict["fr"] = "Code d'invitation"
        invitationCodeTitleDict["th"] = "รหัสคำเชิญ"
        // map["Invitation Code"] = invitationCodeTitleDict

        // Select Other
        var selectOtherDict: [String: String] = [:]
        selectOtherDict["fr"] = "Sélectionner autre"
        selectOtherDict["hi"] = "अन्य चुनें"
        selectOtherDict["ru"] = "Выбрать другое"
        selectOtherDict["it"] = "Seleziona altro"
        selectOtherDict["ja"] = "他の選択"
        selectOtherDict["en"] = "Select Other"
        selectOtherDict["ar"] = "اختر آخر"
        selectOtherDict["pt"] = "Selecionar outro"
        selectOtherDict["de"] = "Andere auswählen"
        selectOtherDict["vi"] = "Chọn khác"
        selectOtherDict["tr"] = "Diğerini Seç"
        selectOtherDict["es"] = "Seleccionar otro"
        selectOtherDict["zh"] = "选择其他"
        selectOtherDict["th"] = "เลือกอื่น"
        selectOtherDict["ko"] = "다른 선택"
        // map["Select Other"] = selectOtherDict

        // The content of the clipboard has been filled in.
        var clipboardFilledDict: [String: String] = [:]
        clipboardFilledDict["ar"] = "تم ملء محتوى الحافظة"
        clipboardFilledDict["pt"] = "O conteúdo da área de transferência foi preenchido"
        clipboardFilledDict["it"] = "Il contenuto degli appunti è stato compilato"
        clipboardFilledDict["de"] = "Der Inhalt der Zwischenablage wurde ausgefüllt"
        clipboardFilledDict["ko"] = "클립보드 내용이 채워졌습니다"
        clipboardFilledDict["zh"] = "剪贴板内容已填充"
        clipboardFilledDict["en"] = "The content of the clipboard has been filled in."
        clipboardFilledDict["ja"] = "クリップボードの内容が入力されました"
        clipboardFilledDict["vi"] = "Nội dung clipboard đã được điền vào"
        clipboardFilledDict["tr"] = "Panodaki içerik dolduruldu"
        clipboardFilledDict["th"] = "เนื้อหาของคลิปบอร์ดถูกกรอกแล้ว"
        clipboardFilledDict["es"] = "El contenido del portapapeles ha sido rellenado"
        clipboardFilledDict["ru"] = "Содержимое буфера обмена было заполнено"
        clipboardFilledDict["hi"] = "क्लिपबोर्ड की सामग्री भर दी गई है"
        clipboardFilledDict["fr"] = "Le contenu du presse-papiers a été rempli"
        // map["The content of the clipboard has been filled in."] = clipboardFilledDict

        // OK
        var okDict: [String: String] = [:]
        okDict["it"] = "OK"
        okDict["hi"] = "ठीक"
        okDict["tr"] = "Tamam"
        okDict["pt"] = "OK"
        okDict["ar"] = "موافق"
        okDict["de"] = "OK"
        okDict["vi"] = "OK"
        okDict["zh"] = "确定"
        okDict["th"] = "ตกลง"
        okDict["en"] = "OK"
        okDict["ru"] = "OK"
        okDict["ja"] = "OK"
        okDict["fr"] = "OK"
        okDict["es"] = "Aceptar"
        okDict["ko"] = "확인"
        // map["OK"] = okDict

        // No Internet Connection
        var noInternetDict: [String: String] = [:]
        noInternetDict["vi"] = "Không có kết nối Internet"
        noInternetDict["tr"] = "İnternet Bağlantısı Yok"
        noInternetDict["de"] = "Keine Internetverbindung"
        noInternetDict["zh"] = "无网络连接"
        noInternetDict["fr"] = "Pas de connexion Internet"
        noInternetDict["en"] = "No Internet Connection"
        noInternetDict["hi"] = "कोई इंटरनेट कनेक्शन नहीं"
        noInternetDict["ar"] = "لا يوجد اتصال بالإنترنت"
        noInternetDict["th"] = "ไม่มีการเชื่อมต่ออินเทอร์เน็ต"
        noInternetDict["es"] = "Sin conexión a Internet"
        noInternetDict["it"] = "Nessuna connessione Internet"
        noInternetDict["ko"] = "인터넷 연결 없음"
        noInternetDict["ru"] = "Нет подключения к Интернету"
        noInternetDict["pt"] = "Sem conexão à Internet"
        noInternetDict["ja"] = "インターネット接続なし"
        // map["No Internet Connection"] = noInternetDict

        // No Network Connection
        var noNetworkDict: [String: String] = [:]
        noNetworkDict["it"] = "Nessuna connessione di rete"
        noNetworkDict["hi"] = "कोई नेटवर्क कनेक्शन नहीं"
        noNetworkDict["pt"] = "Sem conexão de rede"
        noNetworkDict["ja"] = "ネットワーク接続なし"
        noNetworkDict["tr"] = "Ağ Bağlantısı Yok"
        noNetworkDict["ar"] = "لا يوجد اتصال بالشبكة"
        noNetworkDict["en"] = "No Network Connection"
        noNetworkDict["th"] = "ไม่มีการเชื่อมต่อเครือข่าย"
        noNetworkDict["de"] = "Keine Netzwerkverbindung"
        noNetworkDict["ko"] = "네트워크 연결 없음"
        noNetworkDict["fr"] = "Pas de connexion réseau"
        noNetworkDict["zh"] = "无网络连接"
        noNetworkDict["es"] = "Sin conexión de red"
        noNetworkDict["vi"] = "Không có kết nối mạng"
        noNetworkDict["ru"] = "Нет сетевого подключения"
        // map["No Network Connection"] = noNetworkDict

        // No network connection. Please check your internet settings.
        var noNetworkCheckDict: [String: String] = [:]
        noNetworkCheckDict["fr"] = "Pas de conexión réseau. Veuillez vérifier vos paramètres internet"
        noNetworkCheckDict["ar"] = "لا يوجد اتصال بالشبكة. يرجى التحقق من إعدادات الإنترنت الخاصة بك"
        noNetworkCheckDict["it"] = "Nessuna connessione di rete. Si prega di controllare le impostazioni internet"
        noNetworkCheckDict["pt"] = "Sem conexão de rede. Por favor, verifique suas configurações de internet"
        noNetworkCheckDict["zh"] = "无网络连接，请检查网络设置"
        noNetworkCheckDict["tr"] = "Ağ bağlantısı yok. Lütfen internet ayarlarınızı kontrol edin"
        noNetworkCheckDict["en"] = "No network connection. Please check your internet settings."
        noNetworkCheckDict["de"] = "Keine Netzwerkverbindung. Bitte überprüfen Sie Ihre Interneteinstellungen"
        noNetworkCheckDict["ko"] = "네트워크 연결이 없습니다. 인터넷 설정을 확인하세요"
        noNetworkCheckDict["vi"] = "Không có kết nối mạng. Vui lòng kiểm tra cài đặt internet của bạn"
        noNetworkCheckDict["hi"] = "कोई नेटवर्क कनेक्शन नहीं। कृपया अपनी इंटरनेट सेटिंग्स जांचें"
        noNetworkCheckDict["ja"] = "ネットワーク接続がありません。インターネット設定を確認してください"
        noNetworkCheckDict["ru"] = "Нет сетевого подключения. Пожалуйста, проверьте настройки интернета"
        noNetworkCheckDict["th"] = "ไม่มีการเชื่อมต่อเครือข่าย กรุณาตรวจสอบการตั้งค่าอินเทอร์เน็ตของคุณ"
        noNetworkCheckDict["es"] = "No hay conexión de red. Por favor, revise su configuración de internet"
        // map["No network connection. Please check your internet settings."] = noNetworkCheckDict

        // Cancel
        var cancelDict: [String: String] = [:]
        cancelDict["ar"] = "إلغاء"
        cancelDict["it"] = "Annulla"
        cancelDict["th"] = "ยกเลิก"
        cancelDict["de"] = "Abbrechen"
        cancelDict["vi"] = "Hủy"
        cancelDict["tr"] = "İptal"
        cancelDict["pt"] = "Cancelar"
        cancelDict["hi"] = "रद्द करें"
        cancelDict["zh"] = "取消"
        cancelDict["en"] = "Cancel"
        cancelDict["es"] = "Cancelar"
        cancelDict["ja"] = "キャンセル"
        cancelDict["fr"] = "Annuler"
        cancelDict["ru"] = "Отмена"
        cancelDict["ko"] = "취소"
        // map["Cancel"] = cancelDict

        // Open Settings
        var openSettingsDict: [String: String] = [:]
        openSettingsDict["hi"] = "सेटिंग्स खोलें"
        openSettingsDict["it"] = "Apri impostazioni"
        openSettingsDict["de"] = "Einstellungen öffnen"
        openSettingsDict["tr"] = "Ayarları Aç"
        openSettingsDict["ko"] = "설정 열기"
        openSettingsDict["ru"] = "Открыть настройки"
        openSettingsDict["ja"] = "設定を開く"
        openSettingsDict["ar"] = "فتح الإعدادات"
        openSettingsDict["zh"] = "打开设置"
        openSettingsDict["en"] = "Open Settings"
        openSettingsDict["vi"] = "Mở cài đặt"
        openSettingsDict["th"] = "เปิดการตั้งค่า"
        openSettingsDict["es"] = "Abrir configuración"
        openSettingsDict["pt"] = "Abrir configurações"
        openSettingsDict["fr"] = "Ouvrir les paramètres"
        // map["Open Settings"] = openSettingsDict

        // The content of the clipboard is not an invitation code.
        var clipboardNotInviteDict: [String: String] = [:]
        clipboardNotInviteDict["pt"] = "O conteúdo da área de transferência não é um código de convite"
        clipboardNotInviteDict["de"] = "Der Inhalt der Zwischenablage ist kein Einladungscode"
        clipboardNotInviteDict["vi"] = "Nội dung clipboard không phải là mã mời"
        clipboardNotInviteDict["it"] = "Il contenuto degli appunti non è un codice di invito"
        clipboardNotInviteDict["en"] = "The content of the clipboard is not an invitation code."
        clipboardNotInviteDict["fr"] = "Le contenu du presse-papiers n'est pas un code d'invitation"
        clipboardNotInviteDict["th"] = "เนื้อหาของคลิปบอร์ดไม่ใช่รหัสคำเชิญ"
        clipboardNotInviteDict["hi"] = "क्लिपबोर्ड की सामग्री आमंत्रण कोड नहीं है"
        clipboardNotInviteDict["ar"] = "محتوى الحافظة ليس رمز دعوة"
        clipboardNotInviteDict["ja"] = "クリップボードの内容は招待コードではありません"
        clipboardNotInviteDict["ko"] = "클립보드 내용이 초대 코드가 아닙니다"
        clipboardNotInviteDict["tr"] = "Panodaki içerik bir davet kodu değil"
        clipboardNotInviteDict["es"] = "El contenido del portapapeles no es un código de invitación"
        clipboardNotInviteDict["zh"] = "剪贴板内容不是邀请码"
        clipboardNotInviteDict["ru"] = "Содержимое буфера обмена не является кодом приглашения"
        // map["The content of the clipboard is not an invitation code."] = clipboardNotInviteDict
        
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
        
        // Shuffled map assignments
        map["Ready? Let's go!"] = readyLetsGoDict
        map["OK"] = okDict
        map["Start"] = startDict
        map["Cancel"] = cancelDict
        map["No Network Connection"] = noNetworkDict
        map["Invitation Code"] = invitationCodeTitleDict
        map["Open Settings"] = openSettingsDict
        map["Bind Failed"] = bindFailedDict
        map["Select Other"] = selectOtherDict
        map["The content of the clipboard has been filled in."] = clipboardFilledDict
        map["No Internet Connection"] = noInternetDict
        map["Please fill in your invitation code"] = invitationCodeDict
        map["The content of the clipboard is not an invitation code."] = clipboardNotInviteDict
        map["No network connection. Please check your internet settings."] = noNetworkCheckDict
        
        return map
    } ()
    
    private init() {
        let savedCode = ko_getSavedLanguageCode()
        ko_currentLanguageCode = savedCode
        ko_buildCurrentTranslations()
    }
    
    private func ko_buildCurrentTranslations() {
        var result: [String: String] = [:]
        let targetLang = ko_currentLanguageCode
        let fallbackLang = "en"
        
        for entry in ko_translations {
            let key = entry.key
            let langDict = entry.value
            let translation = langDict[targetLang] ?? langDict[fallbackLang] ?? ""
            result[key] = translation
        }
        
        ko_currentTranslations = result
    }
    
    func ko_getDeviceLanguageCode() -> String {
        guard let preferredLang = Locale.preferredLanguages.first else {
            return ko_defaultLanguageCode
        }
        
        let langParts = preferredLang.components(separatedBy: "-")
        guard let mainCode = langParts.first else {
            return ko_defaultLanguageCode
        }
        
        var finalCode = String(mainCode)
        let chineseVariants = ["zh-Hant", "zh-TW", "zh-HK"]
        let isChineseVariant = chineseVariants.contains(finalCode)
        if isChineseVariant {
            finalCode = "zh"
        }
        
        let codeIsValid = ko_validLanguages.contains(finalCode)
        guard codeIsValid else {
            return ko_defaultLanguageCode
        }
        
        return finalCode
    }
    
    func ko_getSavedLanguageCode() -> String {
        let storedValue = UserDefaults.standard.string(forKey: ko_userDefaultLanguageKey)
        if storedValue != nil {
            return storedValue!
        } else {
            let deviceCode = ko_getDeviceLanguageCode()
            return deviceCode
        }
    }
    
    func ko_getCurrentLanguageCode() -> String {
        let activeCode = ko_getSavedLanguageCode()
        return activeCode
    }
    
    func ko_setLanguageCode(_ languageCode: String) {
        let isCodeValid = ko_isValidLanguageCode(languageCode)
        if isCodeValid == false {
            return
        }
        
        ko_currentLanguageCode = languageCode
        
        let storage = UserDefaults.standard
        storage.set(languageCode, forKey: ko_userDefaultLanguageKey)
        storage.synchronize()
        
        ko_buildCurrentTranslations()
    }
    
    func ko_localizedText(_ string: String) -> String {
        let cachedValue = ko_currentTranslations[string]
        if cachedValue != nil {
            return cachedValue!
        }
        return string
    }
    
    private func ko_isValidLanguageCode(_ code: String) -> Bool {
        let isNotValid = !ko_validLanguages.contains(code)
        if isNotValid {
            return false
        }
        return true
    }
}

extension String {
    var ko_localized: String {
        return KoLanguageManager.default.ko_localizedText(self)
    }
}
