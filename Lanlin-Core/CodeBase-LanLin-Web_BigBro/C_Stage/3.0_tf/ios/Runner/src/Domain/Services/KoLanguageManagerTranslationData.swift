//
//  KoLanguageManagerTranslationData.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 语言管理器翻译数据辅助类
class KoLanguageManagerTranslationData {
    
    /// 获取所有翻译数据
    func ko_getAllTranslationData() -> [[String]] {
        var allTranslations: [[String]] = []
        
        // 0: Bind Failed
        var bindFailedData: [String] = []
        bindFailedData.append("Bind Failed")
        bindFailedData.append("绑定失败")
        bindFailedData.append("バインド失敗")
        bindFailedData.append("바인딩 실패")
        bindFailedData.append("การผูกมัดล้มเหลว")
        bindFailedData.append("Liên kết thất bại")
        bindFailedData.append("Ошибка привязки")
        bindFailedData.append("Error de vinculación")
        bindFailedData.append("Échec de la liaison")
        bindFailedData.append("Bindung fehlgeschlagen")
        bindFailedData.append("Falha na vinculação")
        bindFailedData.append("فشل الربط")
        bindFailedData.append("बाइंड विफल")
        bindFailedData.append("Bağlama Başarısız")
        bindFailedData.append("Associazione fallita")
        allTranslations.append(bindFailedData)
        
        // 1: Please fill in your invitation code
        var invitationData: [String] = []
        invitationData.append("Please fill in your invitation code")
        invitationData.append("请填写您的邀请码")
        invitationData.append("招待コードを入力してください")
        invitationData.append("초대 코드를 입력해 주세요")
        invitationData.append("กรุณากรอกรหัสคำเชิญ")
        invitationData.append("Vui lòng điền mã mời của bạn")
        invitationData.append("Пожалуйста, введите ваш код приглашения")
        invitationData.append("Por favor, complete su código de invitación")
        invitationData.append("Veuillez remplir votre código d'invitation")
        invitationData.append("Bitte füllen Sie Ihren Einladungscode aus")
        invitationData.append("Por favor, preencha seu código de convite")
        invitationData.append("يرجى ملء رمز الدعوة الخاص بك")
        invitationData.append("कृपया अपना आमंत्रण कोड भरें")
        invitationData.append("Lütfen davet kodunuzu doldurun")
        invitationData.append("Si prega di compilare il codice di invito")
        allTranslations.append(invitationData)
        
        // 2: Start
        var startData: [String] = []
        startData.append("Start")
        startData.append("开始")
        startData.append("開始")
        startData.append("시작")
        startData.append("เริ่มต้น")
        startData.append("Bắt đầu")
        startData.append("Начать")
        startData.append("Comenzar")
        startData.append("Commencer")
        startData.append("Starten")
        startData.append("Iniciar")
        startData.append("ابدأ")
        startData.append("शुरू")
        startData.append("Başlat")
        startData.append("Inizia")
        allTranslations.append(startData)
        
        // 3: Invitation Code
        var invitationCodeData: [String] = []
        invitationCodeData.append("Invitation Code")
        invitationCodeData.append("邀请码")
        invitationCodeData.append("招待コード")
        invitationCodeData.append("초대 코드")
        invitationCodeData.append("รหัสคำเชิญ")
        invitationCodeData.append("Mã mời")
        invitationCodeData.append("Код приглашения")
        invitationCodeData.append("Código de invitación")
        invitationCodeData.append("Code d'invitation")
        invitationCodeData.append("Einladungscode")
        invitationCodeData.append("Código de convite")
        invitationCodeData.append("رمز الدعوة")
        invitationCodeData.append("आमंत्रण कोड")
        invitationCodeData.append("Davet Kodu")
        invitationCodeData.append("Codice invito")
        allTranslations.append(invitationCodeData)
        
        // 4: Select Other
        var selectOtherData: [String] = []
        selectOtherData.append("Select Other")
        selectOtherData.append("选择其他")
        selectOtherData.append("他の選択")
        selectOtherData.append("다른 선택")
        selectOtherData.append("เลือกอื่น")
        selectOtherData.append("Chọn khác")
        selectOtherData.append("Выбрать другое")
        selectOtherData.append("Seleccionar otro")
        selectOtherData.append("Sélectionner autre")
        selectOtherData.append("Andere auswählen")
        selectOtherData.append("Selecionar outro")
        selectOtherData.append("اختر آخر")
        selectOtherData.append("अन्य चुनें")
        selectOtherData.append("Diğerini Seç")
        selectOtherData.append("Seleziona altro")
        allTranslations.append(selectOtherData)
        
        // 5: The content of the clipboard has been filled in.
        var clipboardFilledData: [String] = []
        clipboardFilledData.append("The content of the clipboard has been filled in.")
        clipboardFilledData.append("剪贴板内容已填充")
        clipboardFilledData.append("クリップボードの内容が入力されました")
        clipboardFilledData.append("클립보드 내용이 채워졌습니다")
        clipboardFilledData.append("เนื้อหาของคลิปบอร์ดถูกกรอกแล้ว")
        clipboardFilledData.append("Nội dung clipboard đã được điền vào")
        clipboardFilledData.append("Содержимое буфера обмена было заполнено")
        clipboardFilledData.append("El contenido del portapapeles ha sido rellenado")
        clipboardFilledData.append("Le contenu du presse-papiers a été rempli")
        clipboardFilledData.append("Der Inhalt der Zwischenablage wurde ausgefüllt")
        clipboardFilledData.append("O conteúdo da área de transferência foi preenchido")
        clipboardFilledData.append("تم ملء محتوى الحافظة")
        clipboardFilledData.append("क्लिपबोर्ड की सामग्री भर दी गई है")
        clipboardFilledData.append("Panodaki içerik dolduruldu")
        clipboardFilledData.append("Il contenuto degli appunti è stato compilato")
        allTranslations.append(clipboardFilledData)
        
        // 6: OK
        var okData: [String] = []
        okData.append("OK")
        okData.append("确定")
        okData.append("OK")
        okData.append("확인")
        okData.append("ตกลง")
        okData.append("OK")
        okData.append("OK")
        okData.append("Aceptar")
        okData.append("OK")
        okData.append("OK")
        okData.append("OK")
        okData.append("موافق")
        okData.append("ठीक")
        okData.append("Tamam")
        okData.append("OK")
        allTranslations.append(okData)
        
        // 7: No Internet Connection
        var noInternetData: [String] = []
        noInternetData.append("No Internet Connection")
        noInternetData.append("无网络连接")
        noInternetData.append("インターネット接続なし")
        noInternetData.append("인터넷 연결 없음")
        noInternetData.append("ไม่มีการเชื่อมต่ออินเทอร์เน็ต")
        noInternetData.append("Không có kết nối Internet")
        noInternetData.append("Нет подключения к Интернету")
        noInternetData.append("Sin conexión a Internet")
        noInternetData.append("Pas de connexion Internet")
        noInternetData.append("Keine Internetverbindung")
        noInternetData.append("Sem conexão à Internet")
        noInternetData.append("لا يوجد اتصال بالإنترنت")
        noInternetData.append("कोई इंटरनेट कनेक्शन नहीं")
        noInternetData.append("İnternet Bağlantısı Yok")
        noInternetData.append("Nessuna connessione Internet")
        allTranslations.append(noInternetData)
        
        // 8: No Network Connection
        var noNetworkData: [String] = []
        noNetworkData.append("No Network Connection")
        noNetworkData.append("无网络连接")
        noNetworkData.append("ネットワーク接続なし")
        noNetworkData.append("네트워크 연결 없음")
        noNetworkData.append("ไม่มีการเชื่อมต่อเครือข่าย")
        noNetworkData.append("Không có kết nối mạng")
        noNetworkData.append("Нет сетевого подключения")
        noNetworkData.append("Sin conexión de red")
        noNetworkData.append("Pas de connexion réseau")
        noNetworkData.append("Keine Netzwerkverbindung")
        noNetworkData.append("Sem conexão de rede")
        noNetworkData.append("لا يوجد اتصال بالشبكة")
        noNetworkData.append("कोई नेटवर्क कनेक्शन नहीं")
        noNetworkData.append("Ağ Bağlantısı Yok")
        noNetworkData.append("Nessuna connessione di rete")
        allTranslations.append(noNetworkData)
        
        // 9: No network connection. Please check your internet settings.
        var noNetworkCheckData: [String] = []
        noNetworkCheckData.append("No network connection. Please check your internet settings.")
        noNetworkCheckData.append("无网络连接，请检查网络设置")
        noNetworkCheckData.append("ネットワーク接続がありません。インターネット設定を確認してください")
        noNetworkCheckData.append("네트워크 연결이 없습니다. 인터넷 설정을 확인하세요")
        noNetworkCheckData.append("ไม่มีการเชื่อมต่อเครือข่าย กรุณาตรวจสอบการตั้งค่าอินเทอร์เน็ตของคุณ")
        noNetworkCheckData.append("Không có kết nối mạng. Vui lòng kiểm tra cài đặt internet của bạn")
        noNetworkCheckData.append("Нет сетевого подключения. Пожалуйста, проверьте настройки интернета")
        noNetworkCheckData.append("No hay conexión de red. Por favor, revise su configuración de internet")
        noNetworkCheckData.append("Pas de conexión réseau. Veuillez vérifier vos paramètres internet")
        noNetworkCheckData.append("Keine Netzwerkverbindung. Bitte überprüfen Sie Ihre Interneteinstellungen")
        noNetworkCheckData.append("Sem conexão de rede. Por favor, verifique suas configurações de internet")
        noNetworkCheckData.append("لا يوجد اتصال بالشبكة. يرجى التحقق من إعدادات الإنترنت الخاصة بك")
        noNetworkCheckData.append("कोई नेटवर्क कनेक्शन नहीं। कृपया अपनी इंटरनेट सेटिंग्स जांचें")
        noNetworkCheckData.append("Ağ bağlantısı yok. Lütfen internet ayarlarınızı kontrol edin")
        noNetworkCheckData.append("Nessuna connessione di rete. Si prega di controllare le impostazioni internet")
        allTranslations.append(noNetworkCheckData)
        
        // 10: Cancel
        var cancelData: [String] = []
        cancelData.append("Cancel")
        cancelData.append("取消")
        cancelData.append("キャンセル")
        cancelData.append("취소")
        cancelData.append("ยกเลิก")
        cancelData.append("Hủy")
        cancelData.append("Отмена")
        cancelData.append("Cancelar")
        cancelData.append("Annuler")
        cancelData.append("Abbrechen")
        cancelData.append("Cancelar")
        cancelData.append("إلغاء")
        cancelData.append("रद्द करें")
        cancelData.append("İptal")
        cancelData.append("Annulla")
        allTranslations.append(cancelData)
        
        // 11: Open Settings
        var openSettingsData: [String] = []
        openSettingsData.append("Open Settings")
        openSettingsData.append("打开设置")
        openSettingsData.append("設定を開く")
        openSettingsData.append("설정 열기")
        openSettingsData.append("เปิดการตั้งค่า")
        openSettingsData.append("Mở cài đặt")
        openSettingsData.append("Открыть настройки")
        openSettingsData.append("Abrir configuración")
        openSettingsData.append("Ouvrir les paramètres")
        openSettingsData.append("Einstellungen öffnen")
        openSettingsData.append("Abrir configurações")
        openSettingsData.append("فتح الإعدادات")
        openSettingsData.append("सेटिंग्स खोलें")
        openSettingsData.append("Ayarları Aç")
        openSettingsData.append("Apri impostazioni")
        allTranslations.append(openSettingsData)
        
        // 12: The content of the clipboard is not an invitation code.
        var clipboardNotInviteData: [String] = []
        clipboardNotInviteData.append("The content of the clipboard is not an invitation code.")
        clipboardNotInviteData.append("剪贴板内容不是邀请码")
        clipboardNotInviteData.append("クリップボードの内容は招待コードではありません")
        clipboardNotInviteData.append("클립보드 내용이 초대 코드가 아닙니다")
        clipboardNotInviteData.append("เนื้อหาของคลิปบอร์ดไม่ใช่รหัสคำเชิญ")
        clipboardNotInviteData.append("Nội dung clipboard không phải là mã mời")
        clipboardNotInviteData.append("Содержимое буфера обмена не является кодом приглашения")
        clipboardNotInviteData.append("El contenido del portapapeles no es un código de invitación")
        clipboardNotInviteData.append("Le contenu du presse-papiers n'est pas un code d'invitation")
        clipboardNotInviteData.append("Der Inhalt der Zwischenablage ist kein Einladungscode")
        clipboardNotInviteData.append("O conteúdo da área de transferência não é um código de convite")
        clipboardNotInviteData.append("محتوى الحافظة ليس رمز دعوة")
        clipboardNotInviteData.append("क्लिपबोर्ड की सामग्री आमंत्रण कोड नहीं है")
        clipboardNotInviteData.append("Panodaki içerik bir davet kodu değil")
        clipboardNotInviteData.append("Il contenuto degli appunti non è un codice di invito")
        allTranslations.append(clipboardNotInviteData)
        
        // 13: Purchase Failed
        var purchaseFailedData: [String] = []
        purchaseFailedData.append("Purchase Failed")
        purchaseFailedData.append("购买失败")
        purchaseFailedData.append("購入に失敗しました")
        purchaseFailedData.append("구매 실패")
        purchaseFailedData.append("การซื้อล้มเหลว")
        purchaseFailedData.append("Mua hàng không thành công")
        purchaseFailedData.append("Покупка не удалась")
        purchaseFailedData.append("Compra fallida")
        purchaseFailedData.append("Achat échoué")
        purchaseFailedData.append("Kauf fehlgeschlagen")
        purchaseFailedData.append("Compra falhou")
        purchaseFailedData.append("فشلت عملية الشراء")
        purchaseFailedData.append("खरीदारी विफल")
        purchaseFailedData.append("Satın alma başarısız")
        purchaseFailedData.append("Acquisto fallito")
        allTranslations.append(purchaseFailedData)
        
        // 14: Ready? Let's go!
        var readyLetsGoData: [String] = []
        readyLetsGoData.append("Ready? Let's go!")
        readyLetsGoData.append("准备好了吗？出发！")
        readyLetsGoData.append("準備はいい？行こう！")
        readyLetsGoData.append("준비됐나요? 출발!")
        readyLetsGoData.append("พร้อมหรือยัง? ไปกันเลย!")
        readyLetsGoData.append("Sẵn sàng chưa? Bắt đầu thôi!")
        readyLetsGoData.append("Готовы? Поехали!")
        readyLetsGoData.append("¿Listo? ¡Vamos!")
        readyLetsGoData.append("Prêt ? C'est parti !")
        readyLetsGoData.append("Bereit? Los geht's!")
        readyLetsGoData.append("Pronto? Vamos lá!")
        readyLetsGoData.append("!مستعد؟ هيا بنا")
        readyLetsGoData.append("तैयार? चलो शुरू करें!")
        readyLetsGoData.append("Hazır mısın? Hadi başlayalım!")
        readyLetsGoData.append("Pronto? Andiamo!")
        allTranslations.append(readyLetsGoData)
        
        return allTranslations
    }
    
    /// 构建key到索引的映射
    func ko_buildKeyIndexMap() -> [String: Int] {
        var map: [String: Int] = [:]
        map["Bind Failed"] = 0
        map["Please fill in your invitation code"] = 1
        map["Start"] = 2
        map["Invitation Code"] = 3
        map["Select Other"] = 4
        map["The content of the clipboard has been filled in."] = 5
        map["OK"] = 6
        map["No Internet Connection"] = 7
        map["No Network Connection"] = 8
        map["No network connection. Please check your internet settings."] = 9
        map["Cancel"] = 10
        map["Open Settings"] = 11
        map["The content of the clipboard is not an invitation code."] = 12
        map["Purchase Failed"] = 13
        map["Ready? Let's go!"] = 14
        return map
    }
}
