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

    private(set) var ko_currentLanguageCode: String = "en"

    /// 支持的应用内语言码
    private var ko_supportedLanguageCodes: [String] = []
    /// 登录等场景的文案表
    private var ko_translations: [String: [String: String]] = [:]

    /// 繁体中文标签统一归一映射表
    private var ko_traditionalChineseAliases: [String: String] = [
        "zh-Hant": "zh",
        "zh-TW": "zh",
        "zh-HK": "zh"
    ]

    /// 原始翻译行：(key, [(lang, text)])
    private typealias KoTranslationRow = (key: String, pairs: [(String, String)])

    private func ko_makeTranslationsMap() -> [String: [String: String]] {
        

        let rows: [KoTranslationRow] = [
            // Bind Failed
            (key: "Bind Failed", pairs: [
                ("en", "Bind Failed"), ("zh", "绑定失败"), ("ja", "バインド失敗"),
                ("ko", "바인딩 실패"), ("th", "การผูกมัดล้มเหลว"), ("vi", "Liên kết thất bại"),
                ("ru", "Ошибка привязки"), ("es", "Error de vinculación"), ("fr", "Échec de la liaison"),
                ("de", "Bindung fehlgeschlagen"), ("pt", "Falha na vinculação"), ("ar", "فشل الربط"),
                ("hi", "बाइंड विफल"), ("tr", "Bağlama Başarısız"), ("it", "Associazione fallita")
            ]),
            // Please fill in your invitation code
            (key: "Please fill in your invitation code", pairs: [
                ("en", "Please fill in your invitation code"), ("zh", "请填写您的邀请码"),
                ("ja", "招待コードを入力してください"), ("ko", "초대 코드를 입력해 주세요"),
                ("th", "กรุณากรอกรหัสคำเชิญ"), ("vi", "Vui lòng điền mã mời của bạn"),
                ("ru", "Пожалуйста, введите ваш код приглашения"),
                ("es", "Por favor, complete su código de invitación"),
                ("fr", "Veuillez remplir votre código d'invitation"),
                ("de", "Bitte füllen Sie Ihren Einladungscode aus"),
                ("pt", "Por favor, preencha seu código de convite"),
                ("ar", "يرجى ملء رمز الدعوة الخاص بك"), ("hi", "कृपया अपना आमंत्रण कोड भरें"),
                ("tr", "Lütfen davet kodunuzu doldurun"), ("it", "Si prega di compilare il codice di invito")
            ]),
            // Start
            (key: "Start", pairs: [
                ("en", "Start"), ("zh", "开始"), ("ja", "開始"), ("ko", "시작"),
                ("th", "เริ่มต้น"), ("vi", "Bắt đầu"), ("ru", "Начать"), ("es", "Comenzar"),
                ("fr", "Commencer"), ("de", "Starten"), ("pt", "Iniciar"), ("ar", "ابدأ"),
                ("hi", "शुरू"), ("tr", "Başlat"), ("it", "Inizia")
            ]),
            // Invitation Code
            (key: "Invitation Code", pairs: [
                ("en", "Invitation Code"), ("zh", "邀请码"), ("ja", "招待コード"),
                ("ko", "초대 코드"), ("th", "รหัสคำเชิญ"), ("vi", "Mã mời"),
                ("ru", "Код приглашения"), ("es", "Código de invitación"), ("fr", "Code d'invitation"),
                ("de", "Einladungscode"), ("pt", "Código de convite"), ("ar", "رمز الدعوة"),
                ("hi", "आमंत्रण कोड"), ("tr", "Davet Kodu"), ("it", "Codice invito")
            ]),
            // Select Other
            (key: "Select Other", pairs: [
                ("en", "Select Other"), ("zh", "选择其他"), ("ja", "他の選択"),
                ("ko", "다른 선택"), ("th", "เลือกอื่น"), ("vi", "Chọn khác"),
                ("ru", "Выбрать другое"), ("es", "Seleccionar otro"), ("fr", "Sélectionner autre"),
                ("de", "Andere auswählen"), ("pt", "Selecionar outro"), ("ar", "اختر آخر"),
                ("hi", "अन्य चुनें"), ("tr", "Diğerini Seç"), ("it", "Seleziona altro")
            ]),
            // The content of the clipboard has been filled in.
            (key: "The content of the clipboard has been filled in.", pairs: [
                ("en", "The content of the clipboard has been filled in."), ("zh", "剪贴板内容已填充"),
                ("ja", "クリップボードの内容が入力されました"), ("ko", "클립보드 내용이 채워졌습니다"),
                ("th", "เนื้อหาของคลิปบอร์ดถูกกรอกแล้ว"), ("vi", "Nội dung clipboard đã được điền vào"),
                ("ru", "Содержимое буфера обмена было заполнено"),
                ("es", "El contenido del portapapeles ha sido rellenado"),
                ("fr", "Le contenu du presse-papiers a été rempli"),
                ("de", "Der Inhalt der Zwischenablage wurde ausgefüllt"),
                ("pt", "O conteúdo da área de transferência foi preenchido"),
                ("ar", "تم ملء محتوى الحافظة"), ("hi", "क्लिपबोर्ड की सामग्री भर दी गई है"),
                ("tr", "Panodaki içerik dolduruldu"), ("it", "Il contenuto degli appunti è stato compilato")
            ]),
            // OK
            (key: "OK", pairs: [
                ("en", "OK"), ("zh", "确定"), ("ja", "OK"), ("ko", "확인"),
                ("th", "ตกลง"), ("vi", "OK"), ("ru", "OK"), ("es", "Aceptar"),
                ("fr", "OK"), ("de", "OK"), ("pt", "OK"), ("ar", "موافق"),
                ("hi", "ठीक"), ("tr", "Tamam"), ("it", "OK")
            ]),
            // No Internet Connection
            (key: "No Internet Connection", pairs: [
                ("en", "No Internet Connection"), ("zh", "无网络连接"),
                ("ja", "インターネット接続なし"), ("ko", "인터넷 연결 없음"),
                ("th", "ไม่มีการเชื่อมต่ออินเทอร์เน็ต"), ("vi", "Không có kết nối Internet"),
                ("ru", "Нет подключения к Интернету"), ("es", "Sin conexión a Internet"),
                ("fr", "Pas de connexion Internet"), ("de", "Keine Internetverbindung"),
                ("pt", "Sem conexão à Internet"), ("ar", "لا يوجد اتصال بالإنترنت"),
                ("hi", "कोई इंटरनेट कनेक्शन नहीं"), ("tr", "İnternet Bağlantısı Yok"),
                ("it", "Nessuna connessione Internet")
            ]),
            // No Network Connection
            (key: "No Network Connection", pairs: [
                ("en", "No Network Connection"), ("zh", "无网络连接"),
                ("ja", "ネットワーク接続なし"), ("ko", "네트워크 연결 없음"),
                ("th", "ไม่มีการเชื่อมต่อเครือข่าย"), ("vi", "Không có kết nối mạng"),
                ("ru", "Нет сетевого подключения"), ("es", "Sin conexión de red"),
                ("fr", "Pas de connexion réseau"), ("de", "Keine Netzwerkverbindung"),
                ("pt", "Sem conexão de rede"), ("ar", "لا يوجد اتصال بالشبكة"),
                ("hi", "कोई नेटवर्क कनेक्शन नहीं"), ("tr", "Ağ Bağlantısı Yok"),
                ("it", "Nessuna connessione di rete")
            ]),
            // No network connection. Please check your internet settings.
            (key: "No network connection. Please check your internet settings.", pairs: [
                ("en", "No network connection. Please check your internet settings."),
                ("zh", "无网络连接，请检查网络设置"),
                ("ja", "ネットワーク接続がありません。インターネット設定を確認してください"),
                ("ko", "네트워크 연결이 없습니다. 인터넷 설정을 확인하세요"),
                ("th", "ไม่มีการเชื่อมต่อเครือข่าย กรุณาตรวจสอบการตั้งค่าอินเทอร์เน็ตของคุณ"),
                ("vi", "Không có kết nối mạng. Vui lòng kiểm tra cài đặt internet của bạn"),
                ("ru", "Нет сетевого подключения. Пожалуйста, проверьте настройки интернета"),
                ("es", "No hay conexión de red. Por favor, revise su configuración de internet"),
                ("fr", "Pas de conexión réseau. Veuillez vérifier vos paramètres internet"),
                ("de", "Keine Netzwerkverbindung. Bitte überprüfen Sie Ihre Interneteinstellungen"),
                ("pt", "Sem conexão de rede. Por favor, verifique suas configurações de internet"),
                ("ar", "لا يوجد اتصال بالشبكة. يرجى التحقق من إعدادات الإنترنت الخاصة بك"),
                ("hi", "कोई नेटवर्क कनेक्शन नहीं। कृपया अपनी इंटरनेट सेटिंग्स जांचें"),
                ("tr", "Ağ bağlantısı yok. Lütfen internet ayarlarınızı kontrol edin"),
                ("it", "Nessuna connessione di rete. Si prega di controllare le impostazioni internet")
            ]),
            // Cancel
            (key: "Cancel", pairs: [
                ("en", "Cancel"), ("zh", "取消"), ("ja", "キャンセル"), ("ko", "취소"),
                ("th", "ยกเลิก"), ("vi", "Hủy"), ("ru", "Отмена"), ("es", "Cancelar"),
                ("fr", "Annuler"), ("de", "Abbrechen"), ("pt", "Cancelar"), ("ar", "إلغاء"),
                ("hi", "रद्द करें"), ("tr", "İptal"), ("it", "Annulla")
            ]),
            // Open Settings
            (key: "Open Settings", pairs: [
                ("en", "Open Settings"), ("zh", "打开设置"), ("ja", "設定を開く"),
                ("ko", "설정 열기"), ("th", "เปิดการตั้งค่า"), ("vi", "Mở cài đặt"),
                ("ru", "Открыть настройки"), ("es", "Abrir configuración"),
                ("fr", "Ouvrir les paramètres"), ("de", "Einstellungen öffnen"),
                ("pt", "Abrir configurações"), ("ar", "فتح الإعدادات"),
                ("hi", "सेटिंग्स खोलें"), ("tr", "Ayarları Aç"), ("it", "Apri impostazioni")
            ]),
            // The content of the clipboard is not an invitation code.
            (key: "The content of the clipboard is not an invitation code.", pairs: [
                ("en", "The content of the clipboard is not an invitation code."),
                ("zh", "剪贴板内容不是邀请码"),
                ("ja", "クリップボードの内容は招待コードではありません"),
                ("ko", "클립보드 내용이 초대 코드가 아닙니다"),
                ("th", "เนื้อหาของคลิปบอร์ดไม่ใช่รหัสคำเชิญ"),
                ("vi", "Nội dung clipboard không phải là mã mời"),
                ("ru", "Содержимое буфера обмена не является кодом приглашения"),
                ("es", "El contenido del portapapeles no es un código de invitación"),
                ("fr", "Le contenu du presse-papiers n'est pas un code d'invitation"),
                ("de", "Der Inhalt der Zwischenablage ist kein Einladungscode"),
                ("pt", "O conteúdo da área de transferência não é um código de convite"),
                ("ar", "محتوى الحافظة ليس رمز دعوة"),
                ("hi", "क्लिपबोर्ड की सामग्री आमंत्रण कोड नहीं है"),
                ("tr", "Panodaki içerik bir davet kodu değil"),
                ("it", "Il contenuto degli appunti non è un codice di invito")
            ]),
            // "Purchase Failed"
            (key: "Purchase Failed", pairs: [
                ("en", "Purchase Failed"), ("zh", "购买失败"), ("ja", "購入に失敗しました"),
                ("ko", "구매 실패"), ("th", "การซื้อล้มเหลว"), ("vi", "Mua hàng không thành công"),
                ("ru", "Покупка не удалась"), ("es", "Compra fallida"), ("fr", "Achat échoué"),
                ("de", "Kauf fehlgeschlagen"), ("pt", "Compra falhou"), ("ar", "فشلت عملية الشراء"),
                ("hi", "खरीदारी विफल"), ("tr", "Satın alma başarısız"), ("it", "Acquisto fallito")
            ]),
            // Ready? Let's go!
            (key: "Ready? Let's go!", pairs: [
                ("en", "Ready? Let's go!"), ("zh", "准备好了吗？出发！"), ("ja", "準備はいい？行こう！"),
                ("ko", "준비됐나요? 출발!"), ("th", "พร้อมหรือยัง? ไปกันเลย!"),
                ("vi", "Sẵn sàng chưa? Bắt đầu thôi!"), ("ru", "Готовы? Поехали!"),
                ("es", "¿Listo? ¡Vamos!"), ("fr", "Prêt ? C'est parti !"),
                ("de", "Bereit? Los geht's!"), ("pt", "Pronto? Vamos lá!"),
                ("ar", "!مستعد؟ هيا بنا"), ("hi", "तैयार? चलो शुरू करें!"),
                ("tr", "Hazır mısın? Hadi başlayalım!"), ("it", "Pronto? Andiamo!")
            ])
        ]

        return rows.reduce(into: [String: [String: String]]()) { result, row in
            result[row.key] = row.pairs.reduce(into: [String: String]()) { dict, pair in
                dict[pair.0] = pair.1
            }
        }
    }

    private func ko_setup() {
        
        let candidates: [() -> String?] = [
            { UserDefaults.standard.string(forKey: self.ko_userDefaultLanguageKey) },
            { self.ko_getDeviceLanguageCode() }
        ]
        ko_currentLanguageCode = candidates.lazy.compactMap { $0() }.first ?? ko_defaultLanguageCode
    }

    public init() {
        ko_supportedLanguageCodes = [
            "en", "zh", "ja", "ko", "th", "vi", "ru", "es", "fr", "de", "pt", "ar", "hi", "tr", "it"
        ]
        ko_translations = ko_makeTranslationsMap()
        ko_setup()
    }
    
    func ko_getDeviceLanguageCode() -> String {
        
        let raw = Locale.preferredLanguages.first ?? ko_defaultLanguageCode
        let resolved = ko_resolveRawLanguageTag(raw)
        return ko_supportedLanguageCodes.contains(resolved) ? resolved : ko_defaultLanguageCode
    }

    /// 将原始语言标签解析为规范语言码（繁中别名归一 + 主码提取）
    private func ko_resolveRawLanguageTag(_ tag: String) -> String {
        if let mapped = ko_traditionalChineseAliases[tag] {
            return mapped
        }
        return tag.components(separatedBy: "-").first ?? ko_defaultLanguageCode
    }
    
    func ko_getSavedLanguageCode() -> String {
        return UserDefaults.standard.string(forKey: ko_userDefaultLanguageKey) ?? ko_getDeviceLanguageCode()
    }
    
    func ko_getCurrentLanguageCode() -> String {
        return ko_getSavedLanguageCode()
    }
    
    func ko_setLanguageCode(_ languageCode: String) {
        
        let writeActions: [() -> Bool] = [
            {
                guard self.ko_isValidLanguageCode(languageCode) else { return false }
                UserDefaults.standard.set(languageCode, forKey: self.ko_userDefaultLanguageKey)
                UserDefaults.standard.synchronize()
                return true
            }
        ]
        if writeActions.first?() == true {
            ko_currentLanguageCode = languageCode
        }
    }
    
    func ko_resetToDeviceLanguage() {
        let deviceLanguage = ko_getDeviceLanguageCode()
        ko_setLanguageCode(deviceLanguage)
    }
    
    func ko_localizedText(_ string: String) -> String {
        
        let currentLang = ko_getCurrentLanguageCode()
        return ko_translations[string].flatMap { $0[currentLang] } ?? string
    }
    
    private func ko_isValidLanguageCode(_ code: String) -> Bool {
        return ko_supportedLanguageCodes.contains(code)
    }
    
    func ko_isCurrentLanguage(_ languageCode: String) -> Bool {
        return ko_currentLanguageCode == languageCode
    }
    
    func ko_getSupportedLanguages() -> [String] {
        return ko_supportedLanguageCodes
    }
}

extension KoLanguageManager: KoLoginLocalizationReadingPort {
    public func ko_currentLanguageCodeString() -> String {
        return ko_getCurrentLanguageCode()
    }
}

extension KoLanguageManager: KoWebLanguageApplyingPort {
    public func ko_applyLanguageCode(_ code: String) {
        ko_setLanguageCode(code)
    }
}
