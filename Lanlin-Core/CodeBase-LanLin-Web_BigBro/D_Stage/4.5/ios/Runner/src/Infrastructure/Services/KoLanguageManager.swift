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
    /// 按语言轴排列的原始翻译数据，每个元素为一种语言的全部译文 [langCode: [key: value]]
    private func ko_buildLangAxisData() -> [[String: String]] {
        return [
            ["__lang__": "en",
             "Bind Failed": "Bind Failed",
             "Please fill in your invitation code": "Please fill in your invitation code",
             "Start": "Start",
             "Invitation Code": "Invitation Code",
             "Select Other": "Select Other",
             "The content of the clipboard has been filled in.": "The content of the clipboard has been filled in.",
             "OK": "OK",
             "No Internet Connection": "No Internet Connection",
             "No Network Connection": "No Network Connection",
             "No network connection. Please check your internet settings.": "No network connection. Please check your internet settings.",
             "Cancel": "Cancel",
             "Open Settings": "Open Settings",
             "The content of the clipboard is not an invitation code.": "The content of the clipboard is not an invitation code.",
             "Purchase Failed": "Purchase Failed",
             "Ready? Let's go!": "Ready? Let's go!"],
            ["__lang__": "zh",
             "Bind Failed": "绑定失败",
             "Please fill in your invitation code": "请填写您的邀请码",
             "Start": "开始",
             "Invitation Code": "邀请码",
             "Select Other": "选择其他",
             "The content of the clipboard has been filled in.": "剪贴板内容已填充",
             "OK": "确定",
             "No Internet Connection": "无网络连接",
             "No Network Connection": "无网络连接",
             "No network connection. Please check your internet settings.": "无网络连接，请检查网络设置",
             "Cancel": "取消",
             "Open Settings": "打开设置",
             "The content of the clipboard is not an invitation code.": "剪贴板内容不是邀请码",
             "Purchase Failed": "购买失败",
             "Ready? Let's go!": "准备好了吗？出发！"],
            ["__lang__": "ja",
             "Bind Failed": "バインド失敗",
             "Please fill in your invitation code": "招待コードを入力してください",
             "Start": "開始",
             "Invitation Code": "招待コード",
             "Select Other": "他の選択",
             "The content of the clipboard has been filled in.": "クリップボードの内容が入力されました",
             "OK": "OK",
             "No Internet Connection": "インターネット接続なし",
             "No Network Connection": "ネットワーク接続なし",
             "No network connection. Please check your internet settings.": "ネットワーク接続がありません。インターネット設定を確認してください",
             "Cancel": "キャンセル",
             "Open Settings": "設定を開く",
             "The content of the clipboard is not an invitation code.": "クリップボードの内容は招待コードではありません",
             "Purchase Failed": "購入に失敗しました",
             "Ready? Let's go!": "準備はいい？行こう！"],
            ["__lang__": "ko",
             "Bind Failed": "바인딩 실패",
             "Please fill in your invitation code": "초대 코드를 입력해 주세요",
             "Start": "시작",
             "Invitation Code": "초대 코드",
             "Select Other": "다른 선택",
             "The content of the clipboard has been filled in.": "클립보드 내용이 채워졌습니다",
             "OK": "확인",
             "No Internet Connection": "인터넷 연결 없음",
             "No Network Connection": "네트워크 연결 없음",
             "No network connection. Please check your internet settings.": "네트워크 연결이 없습니다. 인터넷 설정을 확인하세요",
             "Cancel": "취소",
             "Open Settings": "설정 열기",
             "The content of the clipboard is not an invitation code.": "클립보드 내용이 초대 코드가 아닙니다",
             "Purchase Failed": "구매 실패",
             "Ready? Let's go!": "준비됐나요? 출발!"],
            ["__lang__": "th",
             "Bind Failed": "การผูกมัดล้มเหลว",
             "Please fill in your invitation code": "กรุณากรอกรหัสคำเชิญ",
             "Start": "เริ่มต้น",
             "Invitation Code": "รหัสคำเชิญ",
             "Select Other": "เลือกอื่น",
             "The content of the clipboard has been filled in.": "เนื้อหาของคลิปบอร์ดถูกกรอกแล้ว",
             "OK": "ตกลง",
             "No Internet Connection": "ไม่มีการเชื่อมต่ออินเทอร์เน็ต",
             "No Network Connection": "ไม่มีการเชื่อมต่อเครือข่าย",
             "No network connection. Please check your internet settings.": "ไม่มีการเชื่อมต่อเครือข่าย กรุณาตรวจสอบการตั้งค่าอินเทอร์เน็ตของคุณ",
             "Cancel": "ยกเลิก",
             "Open Settings": "เปิดการตั้งค่า",
             "The content of the clipboard is not an invitation code.": "เนื้อหาของคลิปบอร์ดไม่ใช่รหัสคำเชิญ",
             "Purchase Failed": "การซื้อล้มเหลว",
             "Ready? Let's go!": "พร้อมหรือยัง? ไปกันเลย!"],
            ["__lang__": "vi",
             "Bind Failed": "Liên kết thất bại",
             "Please fill in your invitation code": "Vui lòng điền mã mời của bạn",
             "Start": "Bắt đầu",
             "Invitation Code": "Mã mời",
             "Select Other": "Chọn khác",
             "The content of the clipboard has been filled in.": "Nội dung clipboard đã được điền vào",
             "OK": "OK",
             "No Internet Connection": "Không có kết nối Internet",
             "No Network Connection": "Không có kết nối mạng",
             "No network connection. Please check your internet settings.": "Không có kết nối mạng. Vui lòng kiểm tra cài đặt internet của bạn",
             "Cancel": "Hủy",
             "Open Settings": "Mở cài đặt",
             "The content of the clipboard is not an invitation code.": "Nội dung clipboard không phải là mã mời",
             "Purchase Failed": "Mua hàng không thành công",
             "Ready? Let's go!": "Sẵn sàng chưa? Bắt đầu thôi!"],
            ["__lang__": "ru",
             "Bind Failed": "Ошибка привязки",
             "Please fill in your invitation code": "Пожалуйста, введите ваш код приглашения",
             "Start": "Начать",
             "Invitation Code": "Код приглашения",
             "Select Other": "Выбрать другое",
             "The content of the clipboard has been filled in.": "Содержимое буфера обмена было заполнено",
             "OK": "OK",
             "No Internet Connection": "Нет подключения к Интернету",
             "No Network Connection": "Нет сетевого подключения",
             "No network connection. Please check your internet settings.": "Нет сетевого подключения. Пожалуйста, проверьте настройки интернета",
             "Cancel": "Отмена",
             "Open Settings": "Открыть настройки",
             "The content of the clipboard is not an invitation code.": "Содержимое буфера обмена не является кодом приглашения",
             "Purchase Failed": "Покупка не удалась",
             "Ready? Let's go!": "Готовы? Поехали!"],
            ["__lang__": "es",
             "Bind Failed": "Error de vinculación",
             "Please fill in your invitation code": "Por favor, complete su código de invitación",
             "Start": "Comenzar",
             "Invitation Code": "Código de invitación",
             "Select Other": "Seleccionar otro",
             "The content of the clipboard has been filled in.": "El contenido del portapapeles ha sido rellenado",
             "OK": "Aceptar",
             "No Internet Connection": "Sin conexión a Internet",
             "No Network Connection": "Sin conexión de red",
             "No network connection. Please check your internet settings.": "No hay conexión de red. Por favor, revise su configuración de internet",
             "Cancel": "Cancelar",
             "Open Settings": "Abrir configuración",
             "The content of the clipboard is not an invitation code.": "El contenido del portapapeles no es un código de invitación",
             "Purchase Failed": "Compra fallida",
             "Ready? Let's go!": "¿Listo? ¡Vamos!"],
            ["__lang__": "fr",
             "Bind Failed": "Échec de la liaison",
             "Please fill in your invitation code": "Veuillez remplir votre código d'invitation",
             "Start": "Commencer",
             "Invitation Code": "Code d'invitation",
             "Select Other": "Sélectionner autre",
             "The content of the clipboard has been filled in.": "Le contenu du presse-papiers a été rempli",
             "OK": "OK",
             "No Internet Connection": "Pas de connexion Internet",
             "No Network Connection": "Pas de connexion réseau",
             "No network connection. Please check your internet settings.": "Pas de conexión réseau. Veuillez vérifier vos paramètres internet",
             "Cancel": "Annuler",
             "Open Settings": "Ouvrir les paramètres",
             "The content of the clipboard is not an invitation code.": "Le contenu du presse-papiers n'est pas un code d'invitation",
             "Purchase Failed": "Achat échoué",
             "Ready? Let's go!": "Prêt ? C'est parti !"],
            ["__lang__": "de",
             "Bind Failed": "Bindung fehlgeschlagen",
             "Please fill in your invitation code": "Bitte füllen Sie Ihren Einladungscode aus",
             "Start": "Starten",
             "Invitation Code": "Einladungscode",
             "Select Other": "Andere auswählen",
             "The content of the clipboard has been filled in.": "Der Inhalt der Zwischenablage wurde ausgefüllt",
             "OK": "OK",
             "No Internet Connection": "Keine Internetverbindung",
             "No Network Connection": "Keine Netzwerkverbindung",
             "No network connection. Please check your internet settings.": "Keine Netzwerkverbindung. Bitte überprüfen Sie Ihre Interneteinstellungen",
             "Cancel": "Abbrechen",
             "Open Settings": "Einstellungen öffnen",
             "The content of the clipboard is not an invitation code.": "Der Inhalt der Zwischenablage ist kein Einladungscode",
             "Purchase Failed": "Kauf fehlgeschlagen",
             "Ready? Let's go!": "Bereit? Los geht's!"],
            ["__lang__": "pt",
             "Bind Failed": "Falha na vinculação",
             "Please fill in your invitation code": "Por favor, preencha seu código de convite",
             "Start": "Iniciar",
             "Invitation Code": "Código de convite",
             "Select Other": "Selecionar outro",
             "The content of the clipboard has been filled in.": "O conteúdo da área de transferência foi preenchido",
             "OK": "OK",
             "No Internet Connection": "Sem conexão à Internet",
             "No Network Connection": "Sem conexão de rede",
             "No network connection. Please check your internet settings.": "Sem conexão de rede. Por favor, verifique suas configurações de internet",
             "Cancel": "Cancelar",
             "Open Settings": "Abrir configurações",
             "The content of the clipboard is not an invitation code.": "O conteúdo da área de transferência não é um código de convite",
             "Purchase Failed": "Compra falhou",
             "Ready? Let's go!": "Pronto? Vamos lá!"],
            ["__lang__": "ar",
             "Bind Failed": "فشل الربط",
             "Please fill in your invitation code": "يرجى ملء رمز الدعوة الخاص بك",
             "Start": "ابدأ",
             "Invitation Code": "رمز الدعوة",
             "Select Other": "اختر آخر",
             "The content of the clipboard has been filled in.": "تم ملء محتوى الحافظة",
             "OK": "موافق",
             "No Internet Connection": "لا يوجد اتصال بالإنترنت",
             "No Network Connection": "لا يوجد اتصال بالشبكة",
             "No network connection. Please check your internet settings.": "لا يوجد اتصال بالشبكة. يرجى التحقق من إعدادات الإنترنت الخاصة بك",
             "Cancel": "إلغاء",
             "Open Settings": "فتح الإعدادات",
             "The content of the clipboard is not an invitation code.": "محتوى الحافظة ليس رمز دعوة",
             "Purchase Failed": "فشلت عملية الشراء",
             "Ready? Let's go!": "!مستعد؟ هيا بنا"],
            ["__lang__": "hi",
             "Bind Failed": "बाइंड विफल",
             "Please fill in your invitation code": "कृपया अपना आमंत्रण कोड भरें",
             "Start": "शुरू",
             "Invitation Code": "आमंत्रण कोड",
             "Select Other": "अन्य चुनें",
             "The content of the clipboard has been filled in.": "क्लिपबोर्ड की सामग्री भर दी गई है",
             "OK": "ठीक",
             "No Internet Connection": "कोई इंटरनेट कनेक्शन नहीं",
             "No Network Connection": "कोई नेटवर्क कनेक्शन नहीं",
             "No network connection. Please check your internet settings.": "कोई नेटवर्क कनेक्शन नहीं। कृपया अपनी इंटरनेट सेटिंग्स जांचें",
             "Cancel": "रद्द करें",
             "Open Settings": "सेटिंग्स खोलें",
             "The content of the clipboard is not an invitation code.": "क्लिपबोर्ड की सामग्री आमंत्रण कोड नहीं है",
             "Purchase Failed": "खरीदारी विफल",
             "Ready? Let's go!": "तैयार? चलो शुरू करें!"],
            ["__lang__": "tr",
             "Bind Failed": "Bağlama Başarısız",
             "Please fill in your invitation code": "Lütfen davet kodunuzu doldurun",
             "Start": "Başlat",
             "Invitation Code": "Davet Kodu",
             "Select Other": "Diğerini Seç",
             "The content of the clipboard has been filled in.": "Panodaki içerik dolduruldu",
             "OK": "Tamam",
             "No Internet Connection": "İnternet Bağlantısı Yok",
             "No Network Connection": "Ağ Bağlantısı Yok",
             "No network connection. Please check your internet settings.": "Ağ bağlantısı yok. Lütfen internet ayarlarınızı kontrol edin",
             "Cancel": "İptal",
             "Open Settings": "Ayarları Aç",
             "The content of the clipboard is not an invitation code.": "Panodaki içerik bir davet kodu değil",
             "Purchase Failed": "Satın alma başarısız",
             "Ready? Let's go!": "Hazır mısın? Hadi başlayalım!"],
            ["__lang__": "it",
             "Bind Failed": "Associazione fallita",
             "Please fill in your invitation code": "Si prega di compilare il codice di invito",
             "Start": "Inizia",
             "Invitation Code": "Codice invito",
             "Select Other": "Seleziona altro",
             "The content of the clipboard has been filled in.": "Il contenuto degli appunti è stato compilato",
             "OK": "OK",
             "No Internet Connection": "Nessuna connessione Internet",
             "No Network Connection": "Nessuna connessione di rete",
             "No network connection. Please check your internet settings.": "Nessuna connessione di rete. Si prega di controllare le impostazioni internet",
             "Cancel": "Annulla",
             "Open Settings": "Apri impostazioni",
             "The content of the clipboard is not an invitation code.": "Il contenuto degli appunti non è un codice di invito",
             "Purchase Failed": "Acquisto fallito",
             "Ready? Let's go!": "Pronto? Andiamo!"]
        ]
    }

    /// 将语言轴数据转置为 key -> [lang -> value] 结构
    private func ko_transposeToKeyAxis(_ rows: [[String: String]]) -> [String: [String: String]] {
        var result: [String: [String: String]] = [:]
        for row in rows {
            guard let lang = row["__lang__"] else { continue }
            for (key, value) in row {
                if key == "__lang__" { continue }
                if result[key] == nil {
                    result[key] = [:]
                }
                result[key]![lang] = value
            }
        }
        return result
    }

    private func ko_setup() {
        ko_currentLanguageCode = ko_getSavedLanguageCode()
    }

    public init() {
        ko_supportedLanguageCodes = [
            "en", "zh", "ja", "ko", "th", "vi", "ru", "es", "fr", "de", "pt", "ar", "hi", "tr", "it"
        ]
        let rows = ko_buildLangAxisData()
        ko_translations = ko_transposeToKeyAxis(rows)
        ko_setup()
    }
    /// 责任链节点：从原始语言标签提取基础语言码
    private func ko_extractBaseCode(from rawTag: String) -> String {
        let parts = rawTag.components(separatedBy: "-")
        return parts.first ?? ko_defaultLanguageCode
    }

    /// 责任链节点：将繁体中文变体归一为 zh
    private func ko_normalizeChineseVariant(_ code: String, raw: String) -> String {
        let traditionalTags = ["zh-Hant", "zh-TW", "zh-HK"]
        if traditionalTags.contains(raw) { return "zh" }
        return code
    }

    /// 责任链节点：校验是否受支持，不支持则降级默认
    private func ko_validateOrFallback(_ code: String) -> String {
        return ko_supportedLanguageCodes.contains(code) ? code : ko_defaultLanguageCode
    }

    func ko_getDeviceLanguageCode() -> String {
        guard let rawTag = Locale.preferredLanguages.first else {
            return ko_defaultLanguageCode
        }
        let base = ko_extractBaseCode(from: rawTag)
        let normalized = ko_normalizeChineseVariant(base, raw: rawTag)
        return ko_validateOrFallback(normalized)
    }

    func ko_getSavedLanguageCode() -> String {
        return UserDefaults.standard.string(forKey: ko_userDefaultLanguageKey) ?? ko_getDeviceLanguageCode()
    }

    func ko_getCurrentLanguageCode() -> String {
        return ko_getSavedLanguageCode()
    }
    /// 构建写入上下文，校验通过返回非空字典
    private func ko_buildWriteContext(_ languageCode: String) -> [String: String]? {
        guard ko_isValidLanguageCode(languageCode) else { return nil }
        return ["code": languageCode, "key": ko_userDefaultLanguageKey]
    }

    /// 执行持久化写入并同步内存状态
    private func ko_commitWriteContext(_ ctx: [String: String]) {
        guard let code = ctx["code"], let key = ctx["key"] else { return }
        UserDefaults.standard.set(code, forKey: key)
        UserDefaults.standard.synchronize()
        ko_currentLanguageCode = code
    }

    func ko_setLanguageCode(_ languageCode: String) {
        guard let ctx = ko_buildWriteContext(languageCode) else { return }
        ko_commitWriteContext(ctx)
    }

    func ko_resetToDeviceLanguage() {
        let deviceLanguage = ko_getDeviceLanguageCode()
        ko_setLanguageCode(deviceLanguage)
    }

    func ko_localizedText(_ string: String) -> String {
        let currentLang = ko_getCurrentLanguageCode()

        if let translations = ko_translations[string],
           let translatedText = translations[currentLang] {
            return translatedText
        }

        return string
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
