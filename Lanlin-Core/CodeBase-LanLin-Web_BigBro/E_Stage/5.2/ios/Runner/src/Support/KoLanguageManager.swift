//
//  KoLanguageManager.swift
//  Runner
//
//  Created by apple on 2025/11/19.
//

import Foundation

public class KoLanguageManager {

    static let ko_shared = KoLanguageManager()

    private let ko_userDefaultLanguageKey = "AppLanguageCode"
    private let ko_defaultLanguageCode = "en"

    private(set) var ko_currentLanguageCode: String = "en"

    /// 支持的应用内语言码
    private var ko_supportedLanguageCodes: [String] = []
    /// 登录等场景的文案表
    private var ko_translations: [String: [String: String]] = [:]

    /// 按列键和语言行数据转置为 [key: [lang: text]] 结构
    private func ko_transposeLanguageData(_ rows: [(String, [String])], columns: [String]) -> [String: [String: String]] {
        var result: [String: [String: String]] = [:]
        var colIdx = 0
        while colIdx < columns.count {
            var langDict: [String: String] = [:]
            for rowItem in rows {
                if colIdx < rowItem.1.count {
                    langDict[rowItem.0] = rowItem.1[colIdx]
                }
            }
            result[columns[colIdx]] = langDict
            colIdx += 1
        }
        return result
    }

    private func ko_makeTranslationsMap() -> [String: [String: String]] {
        let keys = [
            "Bind Failed",
            "Please fill in your invitation code",
            "Start",
            "Invitation Code",
            "Select Other",
            "The content of the clipboard has been filled in.",
            "OK",
            "No Internet Connection",
            "No Network Connection",
            "No network connection. Please check your internet settings.",
            "Cancel",
            "Open Settings",
            "The content of the clipboard is not an invitation code.",
            "Purchase Failed",
            "Ready? Let's go!"
        ]

        var langRows: [(String, [String])] = []

        langRows.append(("en", [
            "Bind Failed",
            "Please fill in your invitation code",
            "Start",
            "Invitation Code",
            "Select Other",
            "The content of the clipboard has been filled in.",
            "OK",
            "No Internet Connection",
            "No Network Connection",
            "No network connection. Please check your internet settings.",
            "Cancel",
            "Open Settings",
            "The content of the clipboard is not an invitation code.",
            "Purchase Failed",
            "Ready? Let's go!"
        ]))

        langRows.append(("zh", [
            "绑定失败",
            "请填写您的邀请码",
            "开始",
            "邀请码",
            "选择其他",
            "剪贴板内容已填充",
            "确定",
            "无网络连接",
            "无网络连接",
            "无网络连接，请检查网络设置",
            "取消",
            "打开设置",
            "剪贴板内容不是邀请码",
            "购买失败",
            "准备好了吗？出发！"
        ]))

        langRows.append(("ja", [
            "バインド失敗",
            "招待コードを入力してください",
            "開始",
            "招待コード",
            "他の選択",
            "クリップボードの内容が入力されました",
            "OK",
            "インターネット接続なし",
            "ネットワーク接続なし",
            "ネットワーク接続がありません。インターネット設定を確認してください",
            "キャンセル",
            "設定を開く",
            "クリップボードの内容は招待コードではありません",
            "購入に失敗しました",
            "準備はいい？行こう！"
        ]))

        langRows.append(("ko", [
            "바인딩 실패",
            "초대 코드를 입력해 주세요",
            "시작",
            "초대 코드",
            "다른 선택",
            "클립보드 내용이 채워졌습니다",
            "확인",
            "인터넷 연결 없음",
            "네트워크 연결 없음",
            "네트워크 연결이 없습니다. 인터넷 설정을 확인하세요",
            "취소",
            "설정 열기",
            "클립보드 내용이 초대 코드가 아닙니다",
            "구매 실패",
            "준비됐나요? 출발!"
        ]))

        langRows.append(("th", [
            "การผูกมัดล้มเหลว",
            "กรุณากรอกรหัสคำเชิญ",
            "เริ่มต้น",
            "รหัสคำเชิญ",
            "เลือกอื่น",
            "เนื้อหาของคลิปบอร์ดถูกกรอกแล้ว",
            "ตกลง",
            "ไม่มีการเชื่อมต่ออินเทอร์เน็ต",
            "ไม่มีการเชื่อมต่อเครือข่าย",
            "ไม่มีการเชื่อมต่อเครือข่าย กรุณาตรวจสอบการตั้งค่าอินเทอร์เน็ตของคุณ",
            "ยกเลิก",
            "เปิดการตั้งค่า",
            "เนื้อหาของคลิปบอร์ดไม่ใช่รหัสคำเชิญ",
            "การซื้อล้มเหลว",
            "พร้อมหรือยัง? ไปกันเลย!"
        ]))

        langRows.append(("vi", [
            "Liên kết thất bại",
            "Vui lòng điền mã mời của bạn",
            "Bắt đầu",
            "Mã mời",
            "Chọn khác",
            "Nội dung clipboard đã được điền vào",
            "OK",
            "Không có kết nối Internet",
            "Không có kết nối mạng",
            "Không có kết nối mạng. Vui lòng kiểm tra cài đặt internet của bạn",
            "Hủy",
            "Mở cài đặt",
            "Nội dung clipboard không phải là mã mời",
            "Mua hàng không thành công",
            "Sẵn sàng chưa? Bắt đầu thôi!"
        ]))

        langRows.append(("ru", [
            "Ошибка привязки",
            "Пожалуйста, введите ваш код приглашения",
            "Начать",
            "Код приглашения",
            "Выбрать другое",
            "Содержимое буфера обмена было заполнено",
            "OK",
            "Нет подключения к Интернету",
            "Нет сетевого подключения",
            "Нет сетевого подключения. Пожалуйста, проверьте настройки интернета",
            "Отмена",
            "Открыть настройки",
            "Содержимое буфера обмена не является кодом приглашения",
            "Покупка не удалась",
            "Готовы? Поехали!"
        ]))

        langRows.append(("es", [
            "Error de vinculación",
            "Por favor, complete su código de invitación",
            "Comenzar",
            "Código de invitación",
            "Seleccionar otro",
            "El contenido del portapapeles ha sido rellenado",
            "Aceptar",
            "Sin conexión a Internet",
            "Sin conexión de red",
            "No hay conexión de red. Por favor, revise su configuración de internet",
            "Cancelar",
            "Abrir configuración",
            "El contenido del portapapeles no es un código de invitación",
            "Compra fallida",
            "¿Listo? ¡Vamos!"
        ]))

        langRows.append(("fr", [
            "Échec de la liaison",
            "Veuillez remplir votre código d'invitation",
            "Commencer",
            "Code d'invitation",
            "Sélectionner autre",
            "Le contenu du presse-papiers a été rempli",
            "OK",
            "Pas de connexion Internet",
            "Pas de connexion réseau",
            "Pas de conexión réseau. Veuillez vérifier vos paramètres internet",
            "Annuler",
            "Ouvrir les paramètres",
            "Le contenu du presse-papiers n'est pas un code d'invitation",
            "Achat échoué",
            "Prêt ? C'est parti !"
        ]))

        langRows.append(("de", [
            "Bindung fehlgeschlagen",
            "Bitte füllen Sie Ihren Einladungscode aus",
            "Starten",
            "Einladungscode",
            "Andere auswählen",
            "Der Inhalt der Zwischenablage wurde ausgefüllt",
            "OK",
            "Keine Internetverbindung",
            "Keine Netzwerkverbindung",
            "Keine Netzwerkverbindung. Bitte überprüfen Sie Ihre Interneteinstellungen",
            "Abbrechen",
            "Einstellungen öffnen",
            "Der Inhalt der Zwischenablage ist kein Einladungscode",
            "Kauf fehlgeschlagen",
            "Bereit? Los geht's!"
        ]))

        langRows.append(("pt", [
            "Falha na vinculação",
            "Por favor, preencha seu código de convite",
            "Iniciar",
            "Código de convite",
            "Selecionar outro",
            "O conteúdo da área de transferência foi preenchido",
            "OK",
            "Sem conexão à Internet",
            "Sem conexão de rede",
            "Sem conexão de rede. Por favor, verifique suas configurações de internet",
            "Cancelar",
            "Abrir configurações",
            "O conteúdo da área de transferência não é um código de convite",
            "Compra falhou",
            "Pronto? Vamos lá!"
        ]))

        langRows.append(("ar", [
            "فشل الربط",
            "يرجى ملء رمز الدعوة الخاص بك",
            "ابدأ",
            "رمز الدعوة",
            "اختر آخر",
            "تم ملء محتوى الحافظة",
            "موافق",
            "لا يوجد اتصال بالإنترنت",
            "لا يوجد اتصال بالشبكة",
            "لا يوجد اتصال بالشبكة. يرجى التحقق من إعدادات الإنترنت الخاصة بك",
            "إلغاء",
            "فتح الإعدادات",
            "محتوى الحافظة ليس رمز دعوة",
            "فشلت عملية الشراء",
            "!مستعد؟ هيا بنا"
        ]))

        langRows.append(("hi", [
            "बाइंड विफल",
            "कृपया अपना आमंत्रण कोड भरें",
            "शुरू",
            "आमंत्रण कोड",
            "अन्य चुनें",
            "क्लिपबोर्ड की सामग्री भर दी गई है",
            "ठीक",
            "कोई इंटरनेट कनेक्शन नहीं",
            "कोई नेटवर्क कनेक्शन नहीं",
            "कोई नेटवर्क कनेक्शन नहीं। कृपया अपनी इंटरनेट सेटिंग्स जांचें",
            "रद्द करें",
            "सेटिंग्स खोलें",
            "क्लिपबोर्ड की सामग्री आमंत्रण कोड नहीं है",
            "खरीदारी विफल",
            "तैयार? चलो शुरू करें!"
        ]))

        langRows.append(("tr", [
            "Bağlama Başarısız",
            "Lütfen davet kodunuzu doldurun",
            "Başlat",
            "Davet Kodu",
            "Diğerini Seç",
            "Panodaki içerik dolduruldu",
            "Tamam",
            "İnternet Bağlantısı Yok",
            "Ağ Bağlantısı Yok",
            "Ağ bağlantısı yok. Lütfen internet ayarlarınızı kontrol edin",
            "İptal",
            "Ayarları Aç",
            "Panodaki içerik bir davet kodu değil",
            "Satın alma başarısız",
            "Hazır mısın? Hadi başlayalım!"
        ]))

        langRows.append(("it", [
            "Associazione fallita",
            "Si prega di compilare il codice di invito",
            "Inizia",
            "Codice invito",
            "Seleziona altro",
            "Il contenuto degli appunti è stato compilato",
            "OK",
            "Nessuna connessione Internet",
            "Nessuna connessione di rete",
            "Nessuna connessione di rete. Si prega di controllare le impostazioni internet",
            "Annulla",
            "Apri impostazioni",
            "Il contenuto degli appunti non è un codice di invito",
            "Acquisto fallito",
            "Pronto? Andiamo!"
        ]))

        return ko_transposeLanguageData(langRows, columns: keys)
    }

    private func ko_setup() {
        ko_currentLanguageCode = ko_getSavedLanguageCode()
    }

    public init() {
        ko_supportedLanguageCodes = [
            "en", "zh", "ja", "ko", "th", "vi", "ru", "es", "fr", "de", "pt", "ar", "hi", "tr", "it"
        ]
        ko_translations = ko_makeTranslationsMap()
        ko_setup()
    }

    /// 从原始语言标签解析出有效的语言码
    private func ko_resolveLanguageTag(_ tag: String) -> String {
        let segments = tag.components(separatedBy: "-")
        let candidate = segments.isEmpty ? ko_defaultLanguageCode : segments[0]
        let matched = ko_supportedLanguageCodes.first(where: { $0 == candidate })
        return matched ?? ko_defaultLanguageCode
    }

    func ko_getDeviceLanguageCode() -> String {
        let raw = Locale.preferredLanguages.first ?? ko_defaultLanguageCode
        return ko_resolveLanguageTag(raw)
    }
    
    func ko_getSavedLanguageCode() -> String {
        return KoStorageAdapter.ko_shared.ko_loadString(forKey: ko_userDefaultLanguageKey) ?? ko_getDeviceLanguageCode()
    }
    
    func ko_getCurrentLanguageCode() -> String {
        return ko_getSavedLanguageCode()
    }
    
    func ko_setLanguageCode(_ languageCode: String) {
        let verified = ko_supportedLanguageCodes.first(where: { $0 == languageCode })
        if let accepted = verified {
            KoStorageAdapter.ko_shared.ko_saveString(accepted, forKey: ko_userDefaultLanguageKey)
            ko_currentLanguageCode = accepted
        }
    }
    
    func ko_resetToDeviceLanguage() {
        let deviceLanguage = ko_getDeviceLanguageCode()
        ko_setLanguageCode(deviceLanguage)
    }
    
    func ko_localizedText(_ string: String) -> String {
        let currentLang = ko_getCurrentLanguageCode()
        let candidates = ko_translations[string] ?? [:]
        switch candidates[currentLang] {
        case .some(let text):
            return text
        case .none:
            return string
        }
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
    
    public func ko_currentLanguageCodeString() -> String {
        return ko_getCurrentLanguageCode()
    }
    
    public func ko_applyLanguageCode(_ code: String) {
        ko_setLanguageCode(code)
    }

    static func ko_setLanguage(code: String) {
        ko_shared.ko_setLanguageCode(code)
    }
}
