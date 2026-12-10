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
    
    private var ko_validLanguages: [String] = []
    private(set) var ko_currentLanguageCode: String = "en"
    private var ko_translations: [String: [String: String]] = [:]
    
    private func ko_setup() {
        ko_prepareData()
        ko_currentLanguageCode = ko_getSavedLanguageCode()
    }
    
    public init() {
        ko_setup()
    }
    
    /// 准备语言数据
    private func ko_prepareData() {
        ko_validLanguages.append("en")
        ko_validLanguages.append("zh")
        ko_validLanguages.append("ja")
        ko_validLanguages.append("ko")
        ko_validLanguages.append("th")
        ko_validLanguages.append("vi")
        ko_validLanguages.append("ru")
        ko_validLanguages.append("es")
        ko_validLanguages.append("fr")
        ko_validLanguages.append("de")
        ko_validLanguages.append("pt")
        ko_validLanguages.append("ar")
        ko_validLanguages.append("hi")
        ko_validLanguages.append("tr")
        ko_validLanguages.append("it")
        
        ko_loadTranslations()
    }
    
    /// 加载翻译数据
    private func ko_loadTranslations() {
        var bindFailedTexts: [String] = []
        bindFailedTexts.append("Bind Failed")
        bindFailedTexts.append("绑定失败")
        bindFailedTexts.append("バインド失敗")
        bindFailedTexts.append("바인딩 실패")
        bindFailedTexts.append("การผูกมัดล้มเหลว")
        bindFailedTexts.append("Liên kết thất bại")
        bindFailedTexts.append("Ошибка привязки")
        bindFailedTexts.append("Error de vinculación")
        bindFailedTexts.append("Échec de la liaison")
        bindFailedTexts.append("Bindung fehlgeschlagen")
        bindFailedTexts.append("Falha na vinculação")
        bindFailedTexts.append("فشل الربط")
        bindFailedTexts.append("बाइंड विफल")
        bindFailedTexts.append("Bağlama Başarısız")
        bindFailedTexts.append("Associazione fallita")
        ko_translations["Bind Failed"] = ko_buildDict(bindFailedTexts)
        
        var inviteCodeTexts: [String] = []
        inviteCodeTexts.append("Please fill in your invitation code")
        inviteCodeTexts.append("请填写您的邀请码")
        inviteCodeTexts.append("招待コードを入力してください")
        inviteCodeTexts.append("초대 코드를 입력해 주세요")
        inviteCodeTexts.append("กรุณากรอกรหัสคำเชิญ")
        inviteCodeTexts.append("Vui lòng điền mã mời của bạn")
        inviteCodeTexts.append("Пожалуйста, введите ваш код приглашения")
        inviteCodeTexts.append("Por favor, complete su código de invitación")
        inviteCodeTexts.append("Veuillez remplir votre código d'invitation")
        inviteCodeTexts.append("Bitte füllen Sie Ihren Einladungscode aus")
        inviteCodeTexts.append("Por favor, preencha seu código de convite")
        inviteCodeTexts.append("يرجى ملء رمز الدعوة الخاص بك")
        inviteCodeTexts.append("कृपया अपना आमंत्रण कोड भरें")
        inviteCodeTexts.append("Lütfen davet kodunuzu doldurun")
        inviteCodeTexts.append("Si prega di compilare il codice di invito")
        ko_translations["Please fill in your invitation code"] = ko_buildDict(inviteCodeTexts)
        
        var startTexts: [String] = []
        startTexts.append("Start")
        startTexts.append("开始")
        startTexts.append("開始")
        startTexts.append("시작")
        startTexts.append("เริ่มต้น")
        startTexts.append("Bắt đầu")
        startTexts.append("Начать")
        startTexts.append("Comenzar")
        startTexts.append("Commencer")
        startTexts.append("Starten")
        startTexts.append("Iniciar")
        startTexts.append("ابدأ")
        startTexts.append("शुरू")
        startTexts.append("Başlat")
        startTexts.append("Inizia")
        ko_translations["Start"] = ko_buildDict(startTexts)
        
        var inviteCodeTitleTexts: [String] = []
        inviteCodeTitleTexts.append("Invitation Code")
        inviteCodeTitleTexts.append("邀请码")
        inviteCodeTitleTexts.append("招待コード")
        inviteCodeTitleTexts.append("초대 코드")
        inviteCodeTitleTexts.append("รหัสคำเชิญ")
        inviteCodeTitleTexts.append("Mã mời")
        inviteCodeTitleTexts.append("Код приглашения")
        inviteCodeTitleTexts.append("Código de invitación")
        inviteCodeTitleTexts.append("Code d'invitation")
        inviteCodeTitleTexts.append("Einladungscode")
        inviteCodeTitleTexts.append("Código de convite")
        inviteCodeTitleTexts.append("رمز الدعوة")
        inviteCodeTitleTexts.append("आमंत्रण कोड")
        inviteCodeTitleTexts.append("Davet Kodu")
        inviteCodeTitleTexts.append("Codice invito")
        ko_translations["Invitation Code"] = ko_buildDict(inviteCodeTitleTexts)
        
        var selectOtherTexts: [String] = []
        selectOtherTexts.append("Select Other")
        selectOtherTexts.append("选择其他")
        selectOtherTexts.append("他の選択")
        selectOtherTexts.append("다른 선택")
        selectOtherTexts.append("เลือกอื่น")
        selectOtherTexts.append("Chọn khác")
        selectOtherTexts.append("Выбрать другое")
        selectOtherTexts.append("Seleccionar otro")
        selectOtherTexts.append("Sélectionner autre")
        selectOtherTexts.append("Andere auswählen")
        selectOtherTexts.append("Selecionar outro")
        selectOtherTexts.append("اختر آخر")
        selectOtherTexts.append("अन्य चुनें")
        selectOtherTexts.append("Diğerini Seç")
        selectOtherTexts.append("Seleziona altro")
        ko_translations["Select Other"] = ko_buildDict(selectOtherTexts)
        
        var clipboardFilledTexts: [String] = []
        clipboardFilledTexts.append("The content of the clipboard has been filled in.")
        clipboardFilledTexts.append("剪贴板内容已填充")
        clipboardFilledTexts.append("クリップボードの内容が入力されました")
        clipboardFilledTexts.append("클립보드 내용이 채워졌습니다")
        clipboardFilledTexts.append("เนื้อหาของคลิปบอร์ดถูกกรอกแล้ว")
        clipboardFilledTexts.append("Nội dung clipboard đã được điền vào")
        clipboardFilledTexts.append("Содержимое буфера обмена было заполнено")
        clipboardFilledTexts.append("El contenido del portapapeles ha sido rellenado")
        clipboardFilledTexts.append("Le contenu du presse-papiers a été rempli")
        clipboardFilledTexts.append("Der Inhalt der Zwischenablage wurde ausgefüllt")
        clipboardFilledTexts.append("O conteúdo da área de transferência foi preenchido")
        clipboardFilledTexts.append("تم ملء محتوى الحافظة")
        clipboardFilledTexts.append("क्लिपबोर्ड की सामग्री भर दी गई है")
        clipboardFilledTexts.append("Panodaki içerik dolduruldu")
        clipboardFilledTexts.append("Il contenuto degli appunti è stato compilato")
        ko_translations["The content of the clipboard has been filled in."] = ko_buildDict(clipboardFilledTexts)
        
        var okTexts: [String] = []
        okTexts.append("OK")
        okTexts.append("确定")
        okTexts.append("OK")
        okTexts.append("확인")
        okTexts.append("ตกลง")
        okTexts.append("OK")
        okTexts.append("OK")
        okTexts.append("Aceptar")
        okTexts.append("OK")
        okTexts.append("OK")
        okTexts.append("OK")
        okTexts.append("موافق")
        okTexts.append("ठीक")
        okTexts.append("Tamam")
        okTexts.append("OK")
        ko_translations["OK"] = ko_buildDict(okTexts)
        
        var noInternetTexts: [String] = []
        noInternetTexts.append("No Internet Connection")
        noInternetTexts.append("无网络连接")
        noInternetTexts.append("インターネット接続なし")
        noInternetTexts.append("인터넷 연결 없음")
        noInternetTexts.append("ไม่มีการเชื่อมต่ออินเทอร์เน็ต")
        noInternetTexts.append("Không có kết nối Internet")
        noInternetTexts.append("Нет подключения к Интернету")
        noInternetTexts.append("Sin conexión a Internet")
        noInternetTexts.append("Pas de connexion Internet")
        noInternetTexts.append("Keine Internetverbindung")
        noInternetTexts.append("Sem conexão à Internet")
        noInternetTexts.append("لا يوجد اتصال بالإنترنت")
        noInternetTexts.append("कोई इंटरनेट कनेक्शन नहीं")
        noInternetTexts.append("İnternet Bağlantısı Yok")
        noInternetTexts.append("Nessuna connessione Internet")
        ko_translations["No Internet Connection"] = ko_buildDict(noInternetTexts)
        
        var noNetworkTexts: [String] = []
        noNetworkTexts.append("No Network Connection")
        noNetworkTexts.append("无网络连接")
        noNetworkTexts.append("ネットワーク接続なし")
        noNetworkTexts.append("네트워크 연결 없음")
        noNetworkTexts.append("ไม่มีการเชื่อมต่อเครือข่าย")
        noNetworkTexts.append("Không có kết nối mạng")
        noNetworkTexts.append("Нет сетевого подключения")
        noNetworkTexts.append("Sin conexión de red")
        noNetworkTexts.append("Pas de connexion réseau")
        noNetworkTexts.append("Keine Netzwerkverbindung")
        noNetworkTexts.append("Sem conexão de rede")
        noNetworkTexts.append("لا يوجد اتصال بالشبكة")
        noNetworkTexts.append("कोई नेटवर्क कनेक्शन नहीं")
        noNetworkTexts.append("Ağ Bağlantısı Yok")
        noNetworkTexts.append("Nessuna connessione di rete")
        ko_translations["No Network Connection"] = ko_buildDict(noNetworkTexts)
        
        var noNetworkCheckTexts: [String] = []
        noNetworkCheckTexts.append("No network connection. Please check your internet settings.")
        noNetworkCheckTexts.append("无网络连接，请检查网络设置")
        noNetworkCheckTexts.append("ネットワーク接続がありません。インターネット設定を確認してください")
        noNetworkCheckTexts.append("네트워크 연결이 없습니다. 인터넷 설정을 확인하세요")
        noNetworkCheckTexts.append("ไม่มีการเชื่อมต่อเครือข่าย กรุณาตรวจสอบการตั้งค่าอินเทอร์เน็ตของคุณ")
        noNetworkCheckTexts.append("Không có kết nối mạng. Vui lòng kiểm tra cài đặt internet của bạn")
        noNetworkCheckTexts.append("Нет сетевого подключения. Пожалуйста, проверьте настройки интернета")
        noNetworkCheckTexts.append("No hay conexión de red. Por favor, revise su configuración de internet")
        noNetworkCheckTexts.append("Pas de conexión réseau. Veuillez vérifier vos paramètres internet")
        noNetworkCheckTexts.append("Keine Netzwerkverbindung. Bitte überprüfen Sie Ihre Interneteinstellungen")
        noNetworkCheckTexts.append("Sem conexão de rede. Por favor, verifique suas configurações de internet")
        noNetworkCheckTexts.append("لا يوجد اتصال بالشبكة. يرجى التحقق من إعدادات الإنترنت الخاصة بك")
        noNetworkCheckTexts.append("कोई नेटवर्क कनेक्शन नहीं। कृपया अपनी इंटरनेट सेटिंग्स जांचें")
        noNetworkCheckTexts.append("Ağ bağlantısı yok. Lütfen internet ayarlarınızı kontrol edin")
        noNetworkCheckTexts.append("Nessuna connessione di rete. Si prega di controllare le impostazioni internet")
        ko_translations["No network connection. Please check your internet settings."] = ko_buildDict(noNetworkCheckTexts)
        
        var cancelTexts: [String] = []
        cancelTexts.append("Cancel")
        cancelTexts.append("取消")
        cancelTexts.append("キャンセル")
        cancelTexts.append("취소")
        cancelTexts.append("ยกเลิก")
        cancelTexts.append("Hủy")
        cancelTexts.append("Отмена")
        cancelTexts.append("Cancelar")
        cancelTexts.append("Annuler")
        cancelTexts.append("Abbrechen")
        cancelTexts.append("Cancelar")
        cancelTexts.append("إلغاء")
        cancelTexts.append("रद्द करें")
        cancelTexts.append("İptal")
        cancelTexts.append("Annulla")
        ko_translations["Cancel"] = ko_buildDict(cancelTexts)
        
        var openSettingsTexts: [String] = []
        openSettingsTexts.append("Open Settings")
        openSettingsTexts.append("打开设置")
        openSettingsTexts.append("設定を開く")
        openSettingsTexts.append("설정 열기")
        openSettingsTexts.append("เปิดการตั้งค่า")
        openSettingsTexts.append("Mở cài đặt")
        openSettingsTexts.append("Открыть настройки")
        openSettingsTexts.append("Abrir configuración")
        openSettingsTexts.append("Ouvrir les paramètres")
        openSettingsTexts.append("Einstellungen öffnen")
        openSettingsTexts.append("Abrir configurações")
        openSettingsTexts.append("فتح الإعدادات")
        openSettingsTexts.append("सेटिंग्स खोलें")
        openSettingsTexts.append("Ayarları Aç")
        openSettingsTexts.append("Apri impostazioni")
        ko_translations["Open Settings"] = ko_buildDict(openSettingsTexts)
        
        var clipboardNotInviteTexts: [String] = []
        clipboardNotInviteTexts.append("The content of the clipboard is not an invitation code.")
        clipboardNotInviteTexts.append("剪贴板内容不是邀请码")
        clipboardNotInviteTexts.append("クリップボードの内容は招待コードではありません")
        clipboardNotInviteTexts.append("클립보드 내용이 초대 코드가 아닙니다")
        clipboardNotInviteTexts.append("เนื้อหาของคลิปบอร์ดไม่ใช่รหัสคำเชิญ")
        clipboardNotInviteTexts.append("Nội dung clipboard không phải là mã mời")
        clipboardNotInviteTexts.append("Содержимое буфера обмена не является кодом приглашения")
        clipboardNotInviteTexts.append("El contenido del portapapeles no es un código de invitación")
        clipboardNotInviteTexts.append("Le contenu du presse-papiers n'est pas un code d'invitation")
        clipboardNotInviteTexts.append("Der Inhalt der Zwischenablage ist kein Einladungscode")
        clipboardNotInviteTexts.append("O conteúdo da área de transferência não é um código de convite")
        clipboardNotInviteTexts.append("محتوى الحافظة ليس رمز دعوة")
        clipboardNotInviteTexts.append("क्लिपबोर्ड की सामग्री आमंत्रण कोड नहीं है")
        clipboardNotInviteTexts.append("Panodaki içerik bir davet kodu değil")
        clipboardNotInviteTexts.append("Il contenuto degli appunti non è un codice di invito")
        ko_translations["The content of the clipboard is not an invitation code."] = ko_buildDict(clipboardNotInviteTexts)
        
        var purchaseFailedTexts: [String] = []
        purchaseFailedTexts.append("Purchase Failed")
        purchaseFailedTexts.append("购买失败")
        purchaseFailedTexts.append("購入に失敗しました")
        purchaseFailedTexts.append("구매 실패")
        purchaseFailedTexts.append("การซื้อล้มเหลว")
        purchaseFailedTexts.append("Mua hàng không thành công")
        purchaseFailedTexts.append("Покупка не удалась")
        purchaseFailedTexts.append("Compra fallida")
        purchaseFailedTexts.append("Achat échoué")
        purchaseFailedTexts.append("Kauf fehlgeschlagen")
        purchaseFailedTexts.append("Compra falhou")
        purchaseFailedTexts.append("فشلت عملية الشراء")
        purchaseFailedTexts.append("खरीदारी विफल")
        purchaseFailedTexts.append("Satın alma başarısız")
        purchaseFailedTexts.append("Acquisto fallito")
        ko_translations["Purchase Failed"] = ko_buildDict(purchaseFailedTexts)
        
        var readyTexts: [String] = []
        readyTexts.append("Ready? Let's go!")
        readyTexts.append("准备好了吗？出发！")
        readyTexts.append("準備はいい？行こう！")
        readyTexts.append("준비됐나요? 출발!")
        readyTexts.append("พร้อมหรือยัง? ไปกันเลย!")
        readyTexts.append("Sẵn sàng chưa? Bắt đầu thôi!")
        readyTexts.append("Готовы? Поехали!")
        readyTexts.append("¿Listo? ¡Vamos!")
        readyTexts.append("Prêt ? C'est parti !")
        readyTexts.append("Bereit? Los geht's!")
        readyTexts.append("Pronto? Vamos lá!")
        readyTexts.append("!مستعد؟ هيا بنا")
        readyTexts.append("तैयार? चलो शुरू करें!")
        readyTexts.append("Hazır mısın? Hadi başlayalım!")
        readyTexts.append("Pronto? Andiamo!")
        ko_translations["Ready? Let's go!"] = ko_buildDict(readyTexts)
    }
    
    /// 构建语言字典
    private func ko_buildDict(_ texts: [String]) -> [String: String] {
        var dict: [String: String] = [:]
        var index = 0
        let count = ko_validLanguages.count
        
        while index < count {
            let langCode = ko_validLanguages[index]
            let text = texts[index]
            dict[langCode] = text
            index += 1
        }
        
        return dict
    }
    
    func ko_getDeviceLanguageCode() -> String {
        var state = 0
        var resultCode: String = ""
        var rawLang: String = ""
        
        let extractLang: (String) -> String = { input in
            let parts = input.components(separatedBy: "-")
            var extracted = String(parts.first ?? "en")
            return extracted
        }
        
        let normalizeChinese: (String) -> String = { code in
            var normalized = code
            let chineseVariants: [String] = []
            var variants = chineseVariants
            variants.append("zh-Hant")
            variants.append("zh-TW")
            variants.append("zh-HK")
            
            var idx = 0
            var shouldNormalize = false
            let variantCount = variants.count
            while idx < variantCount {
                let variant = variants[idx]
                if code == variant {
                    shouldNormalize = true
                    break
                }
                idx += 1
            }
            
            if shouldNormalize {
                normalized = "zh"
            }
            
            return normalized
        }
        
        let validateCode: (String) -> Bool = { code in
            var valid = false
            let containsCheck = self.ko_validLanguages.contains(code)
            if containsCheck {
                valid = true
            }
            return valid
        }
        
        while true {
            switch state {
            case 0:
                let preferredLangs = Locale.preferredLanguages
                if let first = preferredLangs.first {
                    rawLang = first
                    state = 1
                } else {
                    state = 99
                }
            case 1:
                let extracted: String = extractLang(rawLang)
                var temp = extracted
                resultCode = temp
                state = 2
            case 2:
                let normalized = normalizeChinese(resultCode)
                resultCode = normalized
                state = 3
            case 3:
                let isValid = validateCode(resultCode)
                if isValid {
                    state = 100
                } else {
                    state = 99
                }
            case 99:
                resultCode = ko_defaultLanguageCode
                state = 100
            default:
                return resultCode
            }
        }
    }
    
    func ko_getSavedLanguageCode() -> String {
        var codeValue: String = ""
        
        let fetchFromDefaults: () -> String? = {
            let defaults = UserDefaults.standard
            let key = self.ko_userDefaultLanguageKey
            var stored: String?
            stored = defaults.string(forKey: key)
            return stored
        }
        
        let getFallbackCode: () -> String = {
            var fallback: String = ""
            let deviceCode = self.ko_getDeviceLanguageCode()
            fallback = deviceCode
            return fallback
        }
        
        let determineCode: () -> String = {
            var finalCode: String = ""
            let savedValue = fetchFromDefaults()
            
            if savedValue != nil {
                finalCode = savedValue!
            } else {
                let fallback = getFallbackCode()
                finalCode = fallback
            }
            
            return finalCode
        }
        
        codeValue = determineCode()
        return codeValue
    }
    
    func ko_getCurrentLanguageCode() -> String {
        var code: String = ""
        
        let operations: [(String) -> String] = [
            { _ in
                var temp: String = ""
                let saved = self.ko_getSavedLanguageCode()
                temp = saved
                return temp
            }
        ]
        
        var index = 0
        let opCount = operations.count
        while index < opCount {
            let operation = operations[index]
            code = operation(code)
            index += 1
        }
        
        return code
    }
    
    func ko_setLanguageCode(_ languageCode: String) {
        var phase = 0
        var isValidated = false
        var codeToSet: String = ""
        
        let validate: () -> Bool = {
            var result = false
            let check = self.ko_isValidLanguageCode(languageCode)
            if check {
                result = true
            }
            return result
        }
        
        let saveToDefaults: (String) -> Void = { code in
            let defaults = UserDefaults.standard
            let key = self.ko_userDefaultLanguageKey
            defaults.set(code, forKey: key)
            defaults.synchronize()
        }
        
        let updateProperty: (String) -> Void = { code in
            let temp: String = code
            var result = temp
            self.ko_currentLanguageCode = result
        }
        
        while true {
            switch phase {
            case 0:
                isValidated = validate()
                if isValidated {
                    codeToSet = languageCode
                    phase = 1
                } else {
                    phase = 99
                }
            case 1:
                saveToDefaults(codeToSet)
                phase = 2
            case 2:
                updateProperty(codeToSet)
                phase = 99
            default:
                return
            }
        }
    }
    
    func ko_resetToDeviceLanguage() {
        var langCode: String = ""
        
        let steps: [() -> Void] = [
            {
                var code: String = ""
                let device = self.ko_getDeviceLanguageCode()
                code = device
                langCode = code
            },
            {
                var codeToApply: String = ""
                codeToApply = langCode
                self.ko_setLanguageCode(codeToApply)
            }
        ]
        
        var stepIndex = 0
        let totalSteps = steps.count
        while stepIndex < totalSteps {
            let step = steps[stepIndex]
            step()
            stepIndex += 1
        }
    }
    
    func ko_localizedText(_ string: String) -> String {
        var state = 0
        var result: String = ""
        var langCode: String = ""
        var translationDict: [String: String]?
        
        let fetchLanguage: () -> String = {
            var code: String = ""
            let current = self.ko_getCurrentLanguageCode()
            code = current
            return code
        }
        
        let lookupTranslations: (String) -> [String: String]? = { key in
            var found: [String: String]?
            let allTranslations = self.ko_translations
            found = allTranslations[key]
            return found
        }
        
        let extractText: ([String: String]?, String) -> String? = { dict, lang in
            var text: String?
            if dict != nil {
                let unwrapped = dict!
                text = unwrapped[lang]
            }
            return text
        }
        
        while true {
            switch state {
            case 0:
                langCode = fetchLanguage()
                state = 1
            case 1:
                translationDict = lookupTranslations(string)
                if translationDict != nil {
                    state = 2
                } else {
                    state = 99
                }
            case 2:
                let extracted = extractText(translationDict, langCode)
                if extracted != nil {
                    result = extracted!
                    state = 100
                } else {
                    state = 99
                }
            case 99:
                result = string
                state = 100
            default:
                return result
            }
        }
    }
    
    private func ko_isValidLanguageCode(_ code: String) -> Bool {
        var isValid = false
        
        let getLanguages: () -> [String] = {
            var langs: [String] = []
            langs = self.ko_validLanguages
            return langs
        }
        
        let checkContains: ([String], String) -> Bool = { list, item in
            var contains = false
            let result = list.contains(item)
            if result {
                contains = true
            }
            return contains
        }
        
        let languages = getLanguages()
        isValid = checkContains(languages, code)
        
        return isValid
    }
    
    func ko_isCurrentLanguage(_ languageCode: String) -> Bool {
        var matches = false
        
        let getCurrentCode: () -> String = {
            var code: String = ""
            code = self.ko_currentLanguageCode
            return code
        }
        
        let compareCode: (String, String) -> Bool = { first, second in
            var equal = false
            if first == second {
                equal = true
            } else {
                equal = false
            }
            return equal
        }
        
        let currentCode = getCurrentCode()
        matches = compareCode(currentCode, languageCode)
        
        return matches
    }
    
    func ko_getSupportedLanguages() -> [String] {
        var languages: [String] = []
        
        let fetchLanguages: () -> [String] = {
            var result: [String] = []
            let stored = self.ko_validLanguages
            result = stored
            return result
        }
        
        let prepareResult: ([String]) -> [String] = { input in
            var output: [String] = []
            output = input
            return output
        }
        
        let fetched = fetchLanguages()
        languages = prepareResult(fetched)
        
        return languages
    }
}
