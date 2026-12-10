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

    private var ko_variantMap: [String: String] = [:]

    /// 将有序值数组按语言码索引组装为字典
    private func ko_assembleEntry(_ values: [String]) -> [String: String] {
        var result: [String: String] = [:]
        let codes = ko_supportedLanguageCodes
        var idx = 0
        while idx < codes.count && idx < values.count {
            result[codes[idx]] = values[idx]
            idx += 1
        }
        return result
    }

    /// 批量将翻译行写入目标字典
    private func ko_batchInsert(_ rows: [(String, [String])], into target: inout [String: [String: String]]) {
        for row in rows {
            target[row.0] = ko_assembleEntry(row.1)
        }
    }

    private func ko_makeTranslationsMap() -> [String: [String: String]] {
        var map: [String: [String: String]] = [:]

        let batch1: [(String, [String])] = [
            ("Bind Failed", [
                "Bind Failed", "绑定失败", "バインド失敗", "바인딩 실패", "การผูกมัดล้มเหลว",
                "Liên kết thất bại", "Ошибка привязки", "Error de vinculación", "Échec de la liaison",
                "Bindung fehlgeschlagen", "Falha na vinculação", "فشل الربط", "बाइंड विफल",
                "Bağlama Başarısız", "Associazione fallita"
            ]),
            ("Please fill in your invitation code", [
                "Please fill in your invitation code", "请填写您的邀请码", "招待コードを入力してください",
                "초대 코드를 입력해 주세요", "กรุณากรอกรหัสคำเชิญ", "Vui lòng điền mã mời của bạn",
                "Пожалуйста, введите ваш код приглашения", "Por favor, complete su código de invitación",
                "Veuillez remplir votre código d'invitation", "Bitte füllen Sie Ihren Einladungscode aus",
                "Por favor, preencha seu código de convite", "يرجى ملء رمز الدعوة الخاص بك",
                "कृपया अपना आमंत्रण कोड भरें", "Lütfen davet kodunuzu doldurun",
                "Si prega di compilare il codice di invito"
            ]),
            ("Start", [
                "Start", "开始", "開始", "시작", "เริ่มต้น",
                "Bắt đầu", "Начать", "Comenzar", "Commencer",
                "Starten", "Iniciar", "ابدأ", "शुरू", "Başlat", "Inizia"
            ]),
            ("Invitation Code", [
                "Invitation Code", "邀请码", "招待コード", "초대 코드", "รหัสคำเชิญ",
                "Mã mời", "Код приглашения", "Código de invitación", "Code d'invitation",
                "Einladungscode", "Código de convite", "رمز الدعوة", "आमंत्रण कोड",
                "Davet Kodu", "Codice invito"
            ])
        ]

        let batch2: [(String, [String])] = [
            ("Select Other", [
                "Select Other", "选择其他", "他の選択", "다른 선택", "เลือกอื่น",
                "Chọn khác", "Выбрать другое", "Seleccionar otro", "Sélectionner autre",
                "Andere auswählen", "Selecionar outro", "اختر آخر", "अन्य चुनें",
                "Diğerini Seç", "Seleziona altro"
            ]),
            ("The content of the clipboard has been filled in.", [
                "The content of the clipboard has been filled in.", "剪贴板内容已填充",
                "クリップボードの内容が入力されました", "클립보드 내용이 채워졌습니다",
                "เนื้อหาของคลิปบอร์ดถูกกรอกแล้ว", "Nội dung clipboard đã được điền vào",
                "Содержимое буфера обмена было заполнено", "El contenido del portapapeles ha sido rellenado",
                "Le contenu du presse-papiers a été rempli", "Der Inhalt der Zwischenablage wurde ausgefüllt",
                "O conteúdo da área de transferência foi preenchido", "تم ملء محتوى الحافظة",
                "क्लिपबोर्ड की सामग्री भर दी गई है", "Panodaki içerik dolduruldu",
                "Il contenuto degli appunti è stato compilato"
            ]),
            ("OK", [
                "OK", "确定", "OK", "확인", "ตกลง",
                "OK", "OK", "Aceptar", "OK",
                "OK", "OK", "موافق", "ठीक", "Tamam", "OK"
            ]),
            ("No Internet Connection", [
                "No Internet Connection", "无网络连接", "インターネット接続なし", "인터넷 연결 없음",
                "ไม่มีการเชื่อมต่ออินเทอร์เน็ต", "Không có kết nối Internet",
                "Нет подключения к Интернету", "Sin conexión a Internet",
                "Pas de connexion Internet", "Keine Internetverbindung",
                "Sem conexão à Internet", "لا يوجد اتصال بالإنترنت",
                "कोई इंटरनेट कनेक्शन नहीं", "İnternet Bağlantısı Yok",
                "Nessuna connessione Internet"
            ])
        ]

        let batch3: [(String, [String])] = [
            ("No Network Connection", [
                "No Network Connection", "无网络连接", "ネットワーク接続なし", "네트워크 연결 없음",
                "ไม่มีการเชื่อมต่อเครือข่าย", "Không có kết nối mạng",
                "Нет сетевого подключения", "Sin conexión de red",
                "Pas de connexion réseau", "Keine Netzwerkverbindung",
                "Sem conexão de rede", "لا يوجد اتصال بالشبكة",
                "कोई नेटवर्क कनेक्शन नहीं", "Ağ Bağlantısı Yok",
                "Nessuna connessione di rete"
            ]),
            ("No network connection. Please check your internet settings.", [
                "No network connection. Please check your internet settings.",
                "无网络连接，请检查网络设置",
                "ネットワーク接続がありません。インターネット設定を確認してください",
                "네트워크 연결이 없습니다. 인터넷 설정을 확인하세요",
                "ไม่มีการเชื่อมต่อเครือข่าย กรุณาตรวจสอบการตั้งค่าอินเทอร์เน็ตของคุณ",
                "Không có kết nối mạng. Vui lòng kiểm tra cài đặt internet của bạn",
                "Нет сетевого подключения. Пожалуйста, проверьте настройки интернета",
                "No hay conexión de red. Por favor, revise su configuración de internet",
                "Pas de conexión réseau. Veuillez vérifier vos paramètres internet",
                "Keine Netzwerkverbindung. Bitte überprüfen Sie Ihre Interneteinstellungen",
                "Sem conexão de rede. Por favor, verifique suas configurações de internet",
                "لا يوجد اتصال بالشبكة. يرجى التحقق من إعدادات الإنترنت الخاصة بك",
                "कोई नेटवर्क कनेक्शन नहीं। कृपया अपनी इंटरनेट सेटिंग्स जांचें",
                "Ağ bağlantısı yok. Lütfen internet ayarlarınızı kontrol edin",
                "Nessuna connessione di rete. Si prega di controllare le impostazioni internet"
            ]),
            ("Cancel", [
                "Cancel", "取消", "キャンセル", "취소", "ยกเลิก",
                "Hủy", "Отмена", "Cancelar", "Annuler",
                "Abbrechen", "Cancelar", "إلغاء", "रद्द करें", "İptal", "Annulla"
            ]),
            ("Open Settings", [
                "Open Settings", "打开设置", "設定を開く", "설정 열기", "เปิดการตั้งค่า",
                "Mở cài đặt", "Открыть настройки", "Abrir configuración",
                "Ouvrir les paramètres", "Einstellungen öffnen", "Abrir configurações",
                "فتح الإعدادات", "सेटिंग्स खोलें", "Ayarları Aç", "Apri impostazioni"
            ])
        ]

        let batch4: [(String, [String])] = [
            ("The content of the clipboard is not an invitation code.", [
                "The content of the clipboard is not an invitation code.",
                "剪贴板内容不是邀请码", "クリップボードの内容は招待コードではありません",
                "클립보드 내용이 초대 코드가 아닙니다", "เนื้อหาของคลิปบอร์ดไม่ใช่รหัสคำเชิญ",
                "Nội dung clipboard không phải là mã mời",
                "Содержимое буфера обмена не является кодом приглашения",
                "El contenido del portapapeles no es un código de invitación",
                "Le contenu du presse-papiers n'est pas un code d'invitation",
                "Der Inhalt der Zwischenablage ist kein Einladungscode",
                "O conteúdo da área de transferência não é um código de convite",
                "محتوى الحافظة ليس رمز دعوة",
                "क्लिपबोर्ड की सामग्री आमंत्रण कोड नहीं है",
                "Panodaki içerik bir davet kodu değil",
                "Il contenuto degli appunti non è un codice di invito"
            ]),
            ("Purchase Failed", [
                "Purchase Failed", "购买失败", "購入に失敗しました", "구매 실패",
                "การซื้อล้มเหลว", "Mua hàng không thành công", "Покупка не удалась",
                "Compra fallida", "Achat échoué", "Kauf fehlgeschlagen",
                "Compra falhou", "فشلت عملية الشراء", "खरीदारी विफल",
                "Satın alma başarısız", "Acquisto fallito"
            ]),
            ("Ready? Let's go!", [
                "Ready? Let's go!", "准备好了吗？出发！", "準備はいい？行こう！",
                "준비됐나요? 출발!", "พร้อมหรือยัง? ไปกันเลย!",
                "Sẵn sàng chưa? Bắt đầu thôi!", "Готовы? Поехали!",
                "¿Listo? ¡Vamos!", "Prêt ? C'est parti !",
                "Bereit? Los geht's!", "Pronto? Vamos lá!",
                "!مستعد؟ هيا بنا", "तैयार? चलो शुरू करें!",
                "Hazır mısın? Hadi başlayalım!", "Pronto? Andiamo!"
            ])
        ]

        ko_batchInsert(batch1, into: &map)
        ko_batchInsert(batch2, into: &map)
        ko_batchInsert(batch3, into: &map)
        ko_batchInsert(batch4, into: &map)

        return map
    }

    /// 将语言标签规范化为支持的基础码
    private func ko_normalizeLanguageTag(_ tag: String) -> String {
        if let mapped = ko_variantMap[tag] {
            return mapped
        }
        return tag.components(separatedBy: "-").first ?? ko_defaultLanguageCode
    }

    private func ko_setup() {
        ko_currentLanguageCode = ko_getSavedLanguageCode()
    }

    public init() {
        ko_supportedLanguageCodes = [
            "en", "zh", "ja", "ko", "th", "vi", "ru", "es", "fr", "de", "pt", "ar", "hi", "tr", "it"
        ]
        ko_variantMap = [
            "zh-Hant": "zh",
            "zh-TW": "zh",
            "zh-HK": "zh"
        ]
        ko_translations = ko_makeTranslationsMap()
        ko_setup()
    }

    func ko_getDeviceLanguageCode() -> String {
        guard let firstLanguage = Locale.preferredLanguages.first else {
            return ko_defaultLanguageCode
        }
        let normalized = ko_normalizeLanguageTag(firstLanguage)
        if ko_supportedLanguageCodes.contains(normalized) {
            return normalized
        }
        return ko_defaultLanguageCode
    }

    func ko_getSavedLanguageCode() -> String {
        return KoStorageAdapter.ko_shared.ko_loadString(forKey: ko_userDefaultLanguageKey) ?? ko_getDeviceLanguageCode()
    }

    func ko_getCurrentLanguageCode() -> String {
        return ko_getSavedLanguageCode()
    }

    /// 提交语言变更到持久层并同步内存状态
    private func ko_commitLanguageChange(_ code: String) {
        KoStorageAdapter.ko_shared.ko_saveString(code, forKey: ko_userDefaultLanguageKey)
        ko_currentLanguageCode = code
    }

    func ko_setLanguageCode(_ languageCode: String) {
        if !ko_supportedLanguageCodes.contains(languageCode) {
            return
        }
        ko_commitLanguageChange(languageCode)
    }

    func ko_resetToDeviceLanguage() {
        ko_setLanguageCode(ko_getDeviceLanguageCode())
    }

    /// 从翻译表中决议指定key对应语言的文案
    private func ko_resolveTranslation(_ key: String, lang: String) -> String? {
        guard let langDict = ko_translations[key] else {
            return nil
        }
        return langDict[lang]
    }

    func ko_localizedText(_ string: String) -> String {
        return ko_resolveTranslation(string, lang: ko_getCurrentLanguageCode()) ?? string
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
