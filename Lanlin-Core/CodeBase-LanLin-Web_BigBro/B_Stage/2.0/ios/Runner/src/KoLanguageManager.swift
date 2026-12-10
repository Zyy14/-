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
        
        return map
    } ()
    
    /// 语言代码加载器
    private func ko_loadLanguageCode() -> String {
        let savedCode = ko_getSavedLanguageCode()
        return savedCode
    }
    
    /// 应用语言设置
    private func ko_applyLanguageSettings(_ code: String) {
        ko_currentLanguageCode = code
    }
    
    private func ko_setup() {
        // 观察者模式：加载→应用
        let languageCode = ko_loadLanguageCode()
        ko_applyLanguageSettings(languageCode)
    }
    
    /// 执行初始化流程
    private func ko_executeInitialization() {
        ko_setup()
    }
    
    private init() {
        // 初始化链：执行设置流程
        ko_executeInitialization()
    }
    
    /// 提取首选语言
    private func ko_extractPreferredLanguage() -> String? {
        let preferredList = Locale.preferredLanguages
        return preferredList.first
    }
    
    /// 解析语言组件
    private func ko_parseLanguageComponents(_ fullLanguage: String) -> String {
        let separator = "-"
        let parts = fullLanguage.components(separatedBy: separator)
        let primaryCode = parts.first ?? "en"
        return String(primaryCode)
    }
    
    /// 规范化中文语言码
    private func ko_normalizeChineseCode(_ code: String) -> String {
        var chineseVariants: [String] = []
        chineseVariants.append("zh-Hant")
        chineseVariants.append("zh-TW")
        chineseVariants.append("zh-HK")
        
        for variant in chineseVariants {
            if code == variant {
                return "zh"
            }
        }
        return code
    }
    
    /// 验证语言码有效性
    private func ko_verifyLanguageCode(_ code: String) -> Bool {
        let validList = ko_validLanguages
        return validList.contains(code)
    }
    
    func ko_getDeviceLanguageCode() -> String {
        // 责任链：提取→解析→规范化→验证→回退
        guard let preferredLang = ko_extractPreferredLanguage() else {
            return ko_defaultLanguageCode
        }
        
        let parsedCode = ko_parseLanguageComponents(preferredLang)
        let normalizedCode = ko_normalizeChineseCode(parsedCode)
        let isValid = ko_verifyLanguageCode(normalizedCode)
        
        if isValid {
            return normalizedCode
        }
        
        return ko_defaultLanguageCode
    }
    
    /// 从存储读取语言码
    private func ko_readStoredLanguage() -> String? {
        let storage = UserDefaults.standard
        let storageKey = ko_userDefaultLanguageKey
        return storage.string(forKey: storageKey)
    }
    
    /// 获取回退语言码
    private func ko_getFallbackLanguage() -> String {
        return ko_getDeviceLanguageCode()
    }
    
    func ko_getSavedLanguageCode() -> String {
        // 策略模式：缓存优先→回退策略
        let storedLang = ko_readStoredLanguage()
        
        if let validStored = storedLang {
            return validStored
        }
        
        return ko_getFallbackLanguage()
    }
    
    /// 查询语言状态
    private func ko_queryLanguageState() -> String {
        return ko_getSavedLanguageCode()
    }
    
    func ko_getCurrentLanguageCode() -> String {
        // 代理模式：转发查询
        let stateResult = ko_queryLanguageState()
        return stateResult
    }
    
    /// 验证语言码是否可用
    private func ko_validateLanguageInput(_ code: String) -> Bool {
        return ko_isValidLanguageCode(code)
    }
    
    /// 持久化语言设置
    private func ko_persistLanguageChoice(_ code: String) {
        let storage = UserDefaults.standard
        let key = ko_userDefaultLanguageKey
        storage.set(code, forKey: key)
    }
    
    /// 同步存储更改
    private func ko_synchronizeStorage() {
        let storage = UserDefaults.standard
        storage.synchronize()
    }
    
    /// 更新当前语言状态
    private func ko_updateCurrentState(_ code: String) {
        ko_currentLanguageCode = code
    }
    
    func ko_setLanguageCode(_ languageCode: String) {
        // 命令链：验证→持久化→同步→状态更新
        let isValidInput = ko_validateLanguageInput(languageCode)
        
        guard isValidInput else {
            return
        }
        
        var operations: [String] = []
        operations.append("persist")
        operations.append("sync")
        operations.append("update")
        
        for operation in operations {
            if operation == "persist" {
                ko_persistLanguageChoice(languageCode)
            } else if operation == "sync" {
                ko_synchronizeStorage()
            } else if operation == "update" {
                ko_updateCurrentState(languageCode)
            }
        }
    }
    
    /// 解析设备语言
    private func ko_resolveDeviceLanguage() -> String {
        return ko_getDeviceLanguageCode()
    }
    
    /// 应用语言设置命令
    private func ko_applyLanguageCommand(_ code: String) {
        ko_setLanguageCode(code)
    }
    
    func ko_resetToDeviceLanguage() {
        // 命令模式：解析→执行
        let targetLanguage = ko_resolveDeviceLanguage()
        ko_applyLanguageCommand(targetLanguage)
    }
    
    /// 查找翻译字典
    private func ko_lookupTranslationDict(_ key: String) -> [String: String]? {
        let translationMap = ko_translations
        return translationMap[key]
    }
    
    /// 从字典提取翻译
    private func ko_extractTranslation(_ dict: [String: String], lang: String) -> String? {
        return dict[lang]
    }
    
    /// 构建回退策略
    private func ko_buildFallbackResult(_ original: String) -> String {
        return original
    }
    
    func ko_localizedText(_ string: String) -> String {
        // 适配器+回退：查找翻译→提取内容→回退原文
        let activeLang = ko_getCurrentLanguageCode()
        
        guard let translationDict = ko_lookupTranslationDict(string) else {
            return ko_buildFallbackResult(string)
        }
        
        guard let localizedValue = ko_extractTranslation(translationDict, lang: activeLang) else {
            return ko_buildFallbackResult(string)
        }
        
        return localizedValue
    }
    
    /// 获取有效语言集合
    private func ko_getValidLanguageSet() -> [String] {
        return ko_validLanguages
    }
    
    /// 执行集合查找
    private func ko_performSetLookup(_ set: [String], target: String) -> Bool {
        for item in set {
            if item == target {
                return true
            }
        }
        return false
    }
    
    private func ko_isValidLanguageCode(_ code: String) -> Bool {
        // 迭代器验证：获取集合→迭代查找
        let validSet = ko_getValidLanguageSet()
        return ko_performSetLookup(validSet, target: code)
    }
    
    /// 获取当前语言状态
    private func ko_getCurrentState() -> String {
        return ko_currentLanguageCode
    }
    
    /// 执行等价性比较
    private func ko_performEquivalenceCheck(_ lhs: String, rhs: String) -> Bool {
        let comparison = (lhs == rhs)
        return comparison
    }
    
    func ko_isCurrentLanguage(_ languageCode: String) -> Bool {
        // 比较器：状态查询→等价判断
        let currentState = ko_getCurrentState()
        return ko_performEquivalenceCheck(currentState, rhs: languageCode)
    }
    
    /// 生成语言列表副本
    private func ko_generateLanguageListCopy() -> [String] {
        let sourceList = ko_validLanguages
        var copiedList: [String] = []
        
        for langCode in sourceList {
            copiedList.append(langCode)
        }
        
        return copiedList
    }
    
    func ko_getSupportedLanguages() -> [String] {
        // 工厂模式：生成语言列表副本
        return ko_generateLanguageListCopy()
    }
}

extension String {
    var ko_localized: String {
        return KoLanguageManager.default.ko_localizedText(self)
    }
}
