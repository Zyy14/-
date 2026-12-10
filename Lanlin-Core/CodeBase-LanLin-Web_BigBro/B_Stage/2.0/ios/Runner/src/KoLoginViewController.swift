//
//  LoginViewController.swift
//  Swift-Web
//
//  Created by waibao on 2025/7/17.
//

import UIKit
import SVProgressHUD
import SnapKit
import Network
import UserNotifications

class KoLoginViewController: UIViewController {
    private let ko_backgroundImageView: UIImageView = {
        let iv = UIImageView(image: UIImage(named: KoApp.default.ko_launchBgName))
        iv.contentMode = .scaleAspectFill
        return iv
    }()
    
    private let ko_indicatorView: UIActivityIndicatorView = {
        let v = UIActivityIndicatorView(style: .gray)
        v.color = UIColor(red: 0x2b / 255.0, green: 0x91 / 255.0, blue: 0xf9 / 255.0, alpha: 1)
        v.startAnimating()
        return v;
    }()
    
    private let ko_contentView: UIView = {
        let v = UIView()
        v.layer.cornerRadius = 20
        v.backgroundColor = .white
        v.layer.borderWidth = 2
        v.layer.borderColor = UIColor(red: 0x30 / 255.0, green: 0xA3 / 255.0, blue: 0xFF / 255.0, alpha: 1).cgColor
        return v
    } ()
    
//    private let ko_logoImageView: UIImageView = {
//        let iv = UIImageView(image: UIImage(named: KoApp.default.ko_roundLogoName))
//        iv.contentMode = .scaleToFill
//        iv.layer.cornerRadius = 20
//        iv.clipsToBounds = true
//        return iv
//    }()
//    
//    private let ko_appNameLabel: UILabel = {
//        let lbl = UILabel()
//        lbl.text = ((Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? ""))
//        lbl.font = UIFont.systemFont(ofSize: 24, weight: .bold)
//        lbl.textColor = UIColor(red: 0x69/255.0, green: 0xFF/255.0, blue: 0x37/255.0, alpha: 1.0)
//        return lbl
//    }()
    
    private let ko_codeArea: UIView = {
        let v = UIView()
        v.backgroundColor = UIColor(red: 242/255.0, green: 248/255.0, blue: 255/255.0, alpha: 1.0)
        v.layer.cornerRadius = 27
        v.layer.masksToBounds = true
        return v
    } ()
    
    private let ko_codeTextField: UITextField = {
        let tf = UITextField()
        tf.attributedPlaceholder = NSAttributedString(string: "Invitation Code".ko_localized, attributes: [.foregroundColor: UIColor.black.withAlphaComponent(0.4), .font: UIFont.systemFont(ofSize: 16, weight: .semibold)])
        tf.textColor = UIColor.black
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        tf.borderStyle = .none
        return tf
    }()
    
    private let ko_startButton: UIButton = {
        let btn = UIButton(type: .custom)
        btn.setTitle("Start".ko_localized, for: .normal)
        btn.titleLabel?.font = .systemFont(ofSize: 18, weight: .semibold)
        btn.contentEdgeInsets = UIEdgeInsets.init(top: 0, left: 20, bottom: 0, right: 20)
        btn.setTitleColor(.white, for: .normal)
        btn.layer.cornerRadius = 17
        btn.backgroundColor = UIColor(red: 33/255.0, green: 150/255.0, blue: 243/255.0, alpha: 1.0)
        return btn
    }()
    
    private let ko_switchOtherArea: UIButton = {
        let v = UIButton()
        return v
    } ()
    
    private let ko_switchOtherText: UILabel = {
        let tf = UILabel()
        tf.text = "Select Other".ko_localized
        tf.textColor = UIColor(red: 64/255.0, green: 64/255.0, blue: 64/255.0, alpha: 1.0)
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        return tf
    }()
    
    private let ko_switchOtherIcon: UIImageView = {
        let iv = UIImageView(image: KoLoginViewController.ko_imageWithName(name: KoApp.default.ko_loginNextName))
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()
    
    private let ko_welcomeLabel: UILabel = {
        let lb = UILabel()
        lb.text = "Ready? Let's go!".ko_localized
        lb.textColor = UIColor(red: 64/255.0, green: 64/255.0, blue: 64/255.0, alpha: 1.0)
        lb.font = UIFont.systemFont(ofSize: 18, weight: .semibold)
        lb.textAlignment = .center
        lb.isHidden = true
        return lb
    }()
    
    private let ko_fastArea: UIButton = {
        let btn = UIButton()
        btn.backgroundColor = UIColor(red: 33/255.0, green: 150/255.0, blue: 243/255.0, alpha: 1.0)
        btn.isHidden = true
        btn.layer.cornerRadius = 27
        btn.layer.masksToBounds = true
        return btn
    } ()
    
    private let ko_fastContentView: UIView = {
        return UIView()
    }()
    
    private let ko_fastIcon: UIImageView = {
        let iv = UIImageView(image: KoLoginViewController.ko_imageWithName(name: KoApp.default.ko_loginFastName))
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()
    
    private let ko_fastLabel: UILabel = {
        let lb = UILabel()
        lb.text = "Start".ko_localized
        lb.textColor = .white
        lb.font = UIFont.systemFont(ofSize: 18, weight: .bold)
        return lb
    }()
    
    private let ko_switchBackArea: UIButton = {
        let v = UIButton()
        v.isHidden = true
        return v
    } ()
    
    private let ko_switchBackText: UILabel = {
        let tf = UILabel()
        tf.text = "Invitation Code".ko_localized
        tf.textColor = UIColor(red: 64/255.0, green: 64/255.0, blue: 64/255.0, alpha: 1.0)
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        return tf
    }()
    
    private let ko_switchBackIcon: UIImageView = {
        let iv = UIImageView(image: KoLoginViewController.ko_imageWithName(name: KoApp.default.ko_loginBackName))
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()
    
    var ko_hasCheckPasteboard = false
    var ko_showFastEntry = false
    let ko_monitor = NWPathMonitor()
    var ko_netReachable = false
    var ko_netAlert: UIAlertController?
    var ko_handleFirstEnter = false
    var ko_onceHasNetwork = false
    
    override func viewDidLoad() {
        super.viewDidLoad()
        if KoApp.default.ko_readKeychain(key: "lastLoginId") != nil {
            ko_showFastEntry = true
        }
        ko_setupUI()
        ko_setupTapToDismissKeyboard()
        ko_observeNotification()
        
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { granted, error in
            DispatchQueue.main.async {
                UIApplication.shared.applicationIconBadgeNumber = 0
            }
        }
        
        KoAPIClient.ko_getConfig { success in
            
        }
        
        ko_isNetworkAvailable { [weak self] result in
            guard let self = self else {
                return
            }
            guard !self.ko_handleFirstEnter else {
                return
            }
            if self.ko_netReachable {
                if !self.ko_handleFirstEnter {
                    self.ko_handleFirstEnter = true
                    self.ko_autoLoginIfNeeded()
                }
            } else {
                if self.ko_onceHasNetwork {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                        if !self.ko_netReachable {
                            self.ko_showNetworkAlert()
                        }
                    }
                }
            }
        }
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) {
            if self.ko_contentView.isHidden {
                self.ko_indicatorView.stopAnimating()
                self.ko_updateInviteUi()
            }
        }
    }
    
    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {
            self.ko_checkPasteboard()
        }
    }
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    func ko_observeNotification() {
                
        let center = NotificationCenter.default
        let observers: [(Selector, Notification.Name)] = [
            (#selector(ko_onInviteCode), Notification.Name(rawValue: "GetInviteCode")),
            (#selector(ko_onBackground), UIApplication.didEnterBackgroundNotification),
            (#selector(ko_onForeground), UIApplication.willEnterForegroundNotification),
            (#selector(ko_keyboardWillShow), UIResponder.keyboardWillShowNotification),
            (#selector(ko_keyboardWillHide), UIResponder.keyboardWillHideNotification)
        ]
        
        for item in observers {
            center.addObserver(self, selector: item.0, name: item.1, object: nil)
        }
    }
    
    @objc func ko_keyboardWillShow(_ notification: Notification) {
        guard let userInfo = notification.userInfo,
              let keyboardFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return
        }
        
        let keyboardHeight = keyboardFrame.height
        UIView.animate(withDuration: duration) {
            self.view.transform = CGAffineTransform(translationX: 0, y: -keyboardHeight / 2)
        }
    }
    
    @objc func ko_keyboardWillHide(_ notification: Notification) {
        guard let userInfo = notification.userInfo,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return
        }
        
        UIView.animate(withDuration: duration) {
            self.view.transform = .identity
        }
    }
    
    func ko_checkPasteboard() {
                
        guard self.view.superview != nil else { return }
        guard !ko_codeArea.isHidden else { return }
        guard !CGSizeEqualToSize(.zero, ko_codeArea.bounds.size) else { return }
        guard !ko_hasCheckPasteboard else { return }
        
        ko_hasCheckPasteboard = true
        
        let pasteboard = UIPasteboard.general
        guard pasteboard.hasStrings else { return }
        
        let content = pasteboard.string
        let expectedLength = 6
        let isValidCode = content?.count == expectedLength
        
        if isValidCode {
            ko_codeTextField.text = content
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
            
            let delay = 0.3
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
                let hasNetwork = self.ko_netReachable
                let noLastLogin = KoApp.default.ko_readKeychain(key: "lastLoginId") == nil
                if hasNetwork && noLastLogin {
                    self.ko_handleStartTapped()
                }
            }
        } else {
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
        }
    }
    
    @objc func ko_onInviteCode(_ n: NSNotification) {
                
        let extractedCode = (n.userInfo?["code"] as? String)
            .flatMap { $0.count > 0 ? $0 : nil }
        
        guard let validCode = extractedCode else { return }
        
        ko_codeTextField.text = validCode
    }
    
    @objc func ko_onBackground(_ n: NSNotification) {
        ko_hasCheckPasteboard = false
    }
    
    @objc func ko_onForeground(_ n: NSNotification) {
                
        DispatchQueue.main.async { [weak self] in
            self?.ko_checkPasteboard()
        }
    }
    
    private func ko_setupUI() {
        view.backgroundColor = .white
        
        view.addSubview(ko_backgroundImageView)
        ko_backgroundImageView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        
//        view.addSubview(ko_logoImageView)
//        ko_logoImageView.snp.makeConstraints { make in
//            make.centerX.equalToSuperview()
//            make.top.equalToSuperview().offset(200)
//            make.width.height.equalTo(100)
//        }
//        
//        view.addSubview(ko_appNameLabel)
//        ko_appNameLabel.snp.makeConstraints { make in
//            make.centerX.equalToSuperview()
//            make.top.equalTo(ko_logoImageView.snp.bottom).offset(8)
//        }
        
        view.addSubview(ko_indicatorView)
        ko_indicatorView.snp.makeConstraints { make in
            make.centerX.equalToSuperview()
            make.bottom.equalTo(view.snp.bottom).offset(-80)
        }
        
        view.addSubview(ko_contentView)
        ko_contentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.equalTo(335)
            make.height.equalTo(183)
        }
        
        ko_contentView.addSubview(ko_codeArea)
        ko_codeArea.snp.makeConstraints { make in
            make.top.equalTo(ko_contentView).offset(50)
            make.width.equalTo(300)
            make.height.equalTo(54)
            make.centerX.equalToSuperview()
        }
        
        ko_codeArea.addSubview(ko_codeTextField)
        ko_codeArea.addSubview(ko_startButton)
        ko_codeTextField.snp.makeConstraints { make in
            make.top.bottom.equalToSuperview()
            make.left.equalToSuperview().offset(16)
            make.right.equalTo(ko_startButton).offset(-10)
        }
        ko_startButton.snp.makeConstraints { make in
            make.centerY.equalToSuperview()
            make.right.equalToSuperview().offset(-10)
            make.height.equalTo(34)
        }
        
        ko_contentView.addSubview(ko_switchOtherArea)
        ko_switchOtherArea.snp.makeConstraints { make in
            make.top.equalTo(ko_codeArea.snp.bottom).offset(25)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_codeArea)
        }
        
        ko_switchOtherArea.addSubview(ko_switchOtherText)
        ko_switchOtherText.snp.makeConstraints { make in
            make.left.centerY.equalToSuperview()
        }
        
        ko_switchOtherArea.addSubview(ko_switchOtherIcon)
        ko_switchOtherIcon.snp.makeConstraints { make in
            make.left.equalTo(ko_switchOtherText.snp.right).offset(8)
            make.right.centerY.equalToSuperview()
            make.width.equalTo(24)
            make.height.equalTo(24)
        }
        
        ko_contentView.addSubview(ko_switchBackArea)
        ko_switchBackArea.snp.makeConstraints { make in
            make.top.equalTo(ko_codeArea)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_codeArea)
        }
        
        ko_switchBackArea.addSubview(ko_switchBackText)
        ko_switchBackText.snp.makeConstraints { make in
            make.right.centerY.equalToSuperview()
        }
        
        ko_switchBackArea.addSubview(ko_switchBackIcon)
        ko_switchBackIcon.snp.makeConstraints { make in
            make.right.equalTo(ko_switchBackText.snp.left).offset(-8)
            make.left.centerY.equalToSuperview()
            make.width.equalTo(24)
            make.height.equalTo(24)
        }
        
        ko_contentView.addSubview(ko_welcomeLabel)
        ko_welcomeLabel.snp.makeConstraints { make in
            make.top.equalTo(ko_contentView).offset(50)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_codeArea)
        }
        
        ko_contentView.addSubview(ko_fastArea)
        ko_fastArea.snp.makeConstraints { make in
            make.top.equalTo(ko_welcomeLabel.snp.bottom).offset(25)
            make.centerX.size.equalTo(ko_codeArea)
        }
        
        ko_fastArea.addSubview(ko_fastContentView)
        ko_fastContentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_fastArea).offset(-20)
        }
        
        ko_fastContentView.addSubview(ko_fastIcon)
        ko_fastIcon.snp.makeConstraints { make in
            make.left.centerY.equalToSuperview()
            make.width.equalTo(20)
            make.height.equalTo(20)
        }
        
        ko_fastContentView.addSubview(ko_fastLabel)
        ko_fastLabel.snp.makeConstraints { make in
            make.left.equalTo(ko_fastIcon.snp.right).offset(15)
            make.right.centerY.equalToSuperview()
        }
        
                
        let targetConfigs: [(UIControl, Selector)] = [
            (ko_startButton, #selector(ko_handleStartTapped)),
            (ko_switchOtherArea, #selector(ko_handleNextTapped)),
            (ko_fastArea, #selector(ko_handleFastTapped)),
            (ko_switchBackArea, #selector(ko_handleBackTapped))
        ]
        
        let eventType = UIControl.Event.touchUpInside
        for config in targetConfigs {
            config.0.addTarget(self, action: config.1, for: eventType)
        }
        
        let hiddenViews = [ko_contentView, ko_codeArea, ko_switchOtherArea]
        hiddenViews.forEach { $0.isHidden = true }
    }
    
    private func ko_setupTapToDismissKeyboard() {
                
        let gestureConfig: (UIGestureRecognizer.Type, Selector, Bool) = (
            UITapGestureRecognizer.self,
            #selector(ko_dismissKeyboard),
            false
        )
        
        let recognizer = gestureConfig.0.init(target: self, action: gestureConfig.1)
        recognizer.cancelsTouchesInView = gestureConfig.2
        view.addGestureRecognizer(recognizer)
    }
    
    @objc private func ko_dismissKeyboard() {
                
        let editableViews = [view].compactMap { $0 }
        editableViews.forEach { $0.endEditing(true) }
    }
    
    @objc private func ko_handleStartTapped() {
                
        let validatedText = ko_codeTextField.text?
            .filter { _ in (ko_codeTextField.text?.count ?? 0) > 0 }
        
        guard let inviteCode = validatedText, inviteCode.count > 0 else {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        
        let setupActions: [(String) -> Void] = [
            { [weak self] _ in self?.ko_dismissKeyboard() },
            { KoApp.default.ko_inviteCode = $0 },
            { _ in SVProgressHUD.show() }
        ]
        
        setupActions.forEach { $0(inviteCode) }
        
        KoAPIClient.ko_manualLogin(value: inviteCode) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_updateInviteUi() {
                
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()
        
        // 审核模式仅对首次安装用户生效（没有进入过B面）
        let isReviewModeForNewUser = KoApp.default.ko_showInvite && !ko_showFastEntry
        
        if isReviewModeForNewUser {
            // 审核模式 + 首次安装用户：只展示快速登录入口 + 欢迎文案
            let visibilityMap: [(UIView, Bool)] = [
                (ko_contentView, false),
                (ko_codeArea, true),
                (ko_welcomeLabel, false),
                (ko_fastArea, false),
                (ko_switchOtherArea, true),
                (ko_switchBackArea, true)
            ]
            for item in visibilityMap {
                item.0.isHidden = item.1
            }
        } else {
            // 非审核模式 或 老用户：正常展示邀请码登录入口
            let visibilityMap: [(UIView, Bool)] = [
                (ko_contentView, false),
                (ko_codeArea, false),
                (ko_welcomeLabel, true),
                (ko_fastArea, true),
                (ko_switchBackArea, true)
            ]
            for item in visibilityMap {
                item.0.isHidden = item.1
            }
            
            // "切换其他方式" 按钮：配置强制显示 或 有历史登录记录时显示
            let shouldShowOther = (KoApp.default.ko_forceShowOtherMethod == true) || ko_showFastEntry
            ko_switchOtherArea.isHidden = !shouldShowOther
        }
        
        let delayTime = 0.1
        DispatchQueue.main.asyncAfter(deadline: .now() + delayTime) {
            self.ko_checkPasteboard()
            let noNetwork = !self.ko_netReachable
            if noNetwork {
                self.ko_showNetworkAlert()
            }
        }
    }
    
    @objc private func ko_handleNextTapped() {
                
        let visibilityStates: [(UIView, Bool)] = [
            (ko_codeArea, true),
            (ko_switchOtherArea, true),
            (ko_welcomeLabel, true),
            (ko_fastArea, false),
            (ko_switchBackArea, false)
        ]
        
        visibilityStates.forEach { $0.0.isHidden = $0.1 }
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleBackTapped() {
                
        let viewStates: [(UIView, Bool)] = [
            (ko_codeArea, false),
            (ko_switchOtherArea, false),
            (ko_welcomeLabel, true),
            (ko_fastArea, true),
            (ko_switchBackArea, true)
        ]
        
        viewStates.forEach { $0.0.isHidden = $0.1 }
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleFastTapped() {
                
        let preLoginActions: [() -> Void] = [
            { [weak self] in self?.ko_dismissKeyboard() },
            { KoApp.default.ko_inviteCode = nil },
            { SVProgressHUD.show() }
        ]
        
        preLoginActions.forEach { $0() }
        
        KoAPIClient.ko_manualLogin(value: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_showLoginMessage(_ message: String) {
                
        let alertConfig: (title: String?, message: String, style: UIAlertController.Style) = (
            nil,
            message,
            .alert
        )
        
        let controller = UIAlertController(
            title: alertConfig.title,
            message: alertConfig.message,
            preferredStyle: alertConfig.style
        )
        
        let actionConfig: (title: String, style: UIAlertAction.Style, handler: ((UIAlertAction) -> Void)?) = (
            "OK".ko_localized,
            .default,
            nil
        )
        
        let okAction = UIAlertAction(
            title: actionConfig.title,
            style: actionConfig.style,
            handler: actionConfig.handler
        )
        controller.addAction(okAction)
        
        present(controller, animated: true)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
                
        ko_indicatorView.startAnimating()
        
        let defaults = UserDefaults.standard
        let toCKey = "toC"
        let shouldDirectEnter = defaults.bool(forKey: toCKey)
        
        let hideActions = { [weak self] in
            guard let self = self else { return }
            self.ko_contentView.isHidden = true
            self.ko_codeArea.isHidden = true
            self.ko_switchOtherArea.isHidden = true
        }
        
        if shouldDirectEnter {
            hideActions()
            
            let waitTime = 0.1
            DispatchQueue.main.asyncAfter(deadline: .now() + waitTime) {
                guard let delegate = UIApplication.shared.delegate as? AppDelegate else { return }
                let webVC = KoWebViewController()
                let navVC = KoNavigationController(rootViewController: webVC)
                delegate.window?.rootViewController = navVC
                delegate.window?.makeKeyAndVisible()
            }
        } else {
            hideActions()
            
            KoAPIClient.ko_autoLogin { [weak self] loginData in
                guard let strongSelf = self else { return }
                
                strongSelf.ko_indicatorView.stopAnimating()
                
                let resultValue = loginData["result"] as? Bool
                let isSuccess = (resultValue == true)
                
                if !isSuccess {
                    KoApp.default.ko_clearLoginData()
                    strongSelf.ko_onFirstStart()
                }
                
                var modifiedData = loginData
                modifiedData["autoLogin"] = true
                strongSelf.ko_handleLoginResp(modifiedData)
            }
        }
    }
    
    @objc func ko_onFirstStart() {
                
        ko_indicatorView.startAnimating()
        
        KoAPIClient.ko_getConfig { [weak self] configSuccess in
            guard let strongSelf = self else { return }
            
            if configSuccess {
                strongSelf.ko_updateInviteUi()
            } else {
                let hasNetwork = strongSelf.ko_netReachable
                if hasNetwork {
                    let message = "No Internet Connection".ko_localized
                    SVProgressHUD.showInfo(withStatus: message)
                } else {
                    strongSelf.ko_showNetworkAlert()
                }
            }
            
            strongSelf.ko_indicatorView.stopAnimating()
        }
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
                
        let resultValue = data["result"] as? Bool
        let loginSuccess = (resultValue == true)
        
        if loginSuccess {
            SVProgressHUD.dismiss()
            
            guard let delegate = UIApplication.shared.delegate as? AppDelegate else { return }
            
            let strategyDict = KoApp.default.ko_strategy
            let isReviewPackage = (strategyDict?["isReviewPkg"] as? Bool) == true
            
            if isReviewPackage {
                delegate.changeRootViewController()
            } else {
                let defaults = UserDefaults.standard
                defaults.removeObject(forKey: "toC")
                
                let webViewController = KoWebViewController()
                let navigationController = KoNavigationController(rootViewController: webViewController)
                delegate.window?.rootViewController = navigationController
                delegate.window?.makeKeyAndVisible()
                
                let userId = KoApp.default.ko_userId
                KoApp.default.ko_saveKeychain(key: "lastLoginId", value: userId)
            }
            
            let inviteCode = KoApp.default.ko_inviteCode
            let hasInviteCode = (inviteCode?.count ?? 0) > 0
            
            if hasInviteCode, let code = inviteCode {
                let params: [String: String] = ["code": code]
                KoAPIClient.ko_bindInviteCode(params) { _ in }
            }
        } else {
            KoApp.default.ko_inviteCode = nil
            
            let isAutoLogin = (data["autoLogin"] as? Bool) == true
            if isAutoLogin {
                SVProgressHUD.dismiss()
                ko_checkPasteboard()
                return
            }
            
            let hasNetwork = ko_netReachable
            if hasNetwork {
                let errorMessage = data["msg"] as? String
                let hasMessage = (errorMessage?.count ?? 0) > 0
                
                if hasMessage, let msg = errorMessage {
                    KoLoginViewController.ko_googleTranslate(msg) { translatedText in
                        SVProgressHUD.dismiss()
                        let displayMessage = ((translatedText?.count ?? 0) > 0) ? translatedText! : msg
                        self.ko_showLoginMessage(displayMessage)
                    }
                } else {
                    SVProgressHUD.dismiss()
                    let noConnectionText = "No Internet Connection".ko_localized
                    SVProgressHUD.showInfo(withStatus: noConnectionText)
                }
            } else {
                SVProgressHUD.dismiss()
                ko_showNetworkAlert()
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
                
        ko_netAlert?.dismiss(animated: true)
        
        let alertController = UIAlertController(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            preferredStyle: .alert
        )
        
        let actionConfigs: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)] = [
            ("Cancel".ko_localized, .cancel, nil),
            ("Open Settings".ko_localized, .default, { _ in
                URL(string: UIApplication.openSettingsURLString)
                    .map { UIApplication.shared.open($0) }
            })
        ]
        
        actionConfigs
            .map { UIAlertAction(title: $0.0, style: $0.1, handler: $0.2) }
            .forEach { alertController.addAction($0) }
        
        present(alertController, animated: true)
        ko_netAlert = alertController
    }
    
    /// 检查网络可用性
    fileprivate func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
                
        ko_monitor.pathUpdateHandler = { [weak self] networkPath in
            guard let strongSelf = self else { return }
            
            let mainQueue = DispatchQueue.main
            mainQueue.async {
                let pathStatus = networkPath.status
                let isConnected = (pathStatus == .satisfied)
                
                if isConnected {
                    strongSelf.ko_onceHasNetwork = true
                    strongSelf.ko_netReachable = true
                    
                    let currentAlert = strongSelf.ko_netAlert
                    currentAlert?.dismiss(animated: true)
                    strongSelf.ko_netAlert = nil
                    
                    let resultValue = true
                    completion(resultValue)
                } else {
                    strongSelf.ko_netReachable = false
                    
                    let resultValue = false
                    completion(resultValue)
                }
            }
        }
        
        let monitorQueue = DispatchQueue(label: "")
        ko_monitor.start(queue: monitorQueue)
    }
    
    static func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
                
        let apiKey = KoApp.default.ko_googleKey
        let hasValidKey = apiKey.count > 0
        
        guard hasValidKey else {
            completion(nil)
            return
        }
        
        let languageCode = KoLanguageManager.default.ko_getCurrentLanguageCode()
        let baseURL = "https://translation.googleapis.com/language/translate/v2"
        
        guard var components = URLComponents(string: baseURL) else {
            completion(nil)
            return
        }
        
        var queryItems: [URLQueryItem] = []
        queryItems.append(URLQueryItem(name: "key", value: apiKey))
        queryItems.append(URLQueryItem(name: "target", value: languageCode))
        queryItems.append(URLQueryItem(name: "q", value: content))
        queryItems.append(URLQueryItem(name: "format", value: "text"))
        components.queryItems = queryItems
        
        guard let requestURL = components.url else {
            completion(nil)
            return
        }
        
        var urlRequest = URLRequest(url: requestURL)
        urlRequest.httpMethod = "GET"
        urlRequest.timeoutInterval = 5.0
        
        let session = URLSession.shared
        let dataTask = session.dataTask(with: urlRequest) { responseData, responseObject, errorObject in
            
            let hasError = (errorObject != nil)
            if hasError {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            
            guard let validData = responseData else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            
            do {
                let jsonObject = try JSONSerialization.jsonObject(with: validData)
                
                guard let rootDict = jsonObject as? [String: Any],
                      let dataNode = rootDict["data"] as? [String: Any],
                      let translationsList = dataNode["translations"] as? [[String: Any]] else {
                    DispatchQueue.main.async { completion(nil) }
                    return
                }
                
                var extractedText = ""
                for translationItem in translationsList {
                    if let text = translationItem["translatedText"] as? String {
                        extractedText = text
                        break
                    }
                }
                
                let finalResult = extractedText.isEmpty ? nil : extractedText
                DispatchQueue.main.async { completion(finalResult) }
                
            } catch {
                DispatchQueue.main.async { completion(nil) }
            }
        }
        
        dataTask.resume()
    }
    
    /// 加载和解密图片资源
    static func ko_imageWithName(name: String) -> UIImage? {
        let resourcePath = Bundle.main.path(forResource: name, ofType: nil)
        guard let path = resourcePath else { return nil }
        
        let fileURL = URL(fileURLWithPath: path)
        let readOptions = Data.ReadingOptions.mappedIfSafe
        guard let fileData = try? Data(contentsOf: fileURL, options: readOptions) else { return nil }
        
        let minDataLength = 2
        guard fileData.count > minDataLength else { return nil }
        
        let dataBytes = [UInt8](fileData)
        let byteCount = dataBytes.count
        
        let headerLength = 8
        if byteCount >= headerLength {
            let expectedPNGHeader: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
            let actualHeader = Array(dataBytes.prefix(headerLength))
            let matchesPNG = actualHeader == expectedPNGHeader
            
            let jpgFirstByte = 0xFF
            let jpgSecondByte = 0xD8
            let matchesJPG = (dataBytes[0] == jpgFirstByte) && (dataBytes[1] == jpgSecondByte)
            
            let isStandardFormat = matchesPNG || matchesJPG
            if isStandardFormat {
                return UIImage(data: fileData)
            }
        }
        
        let encryptionKey = dataBytes[0]
        let encryptedBytes = dataBytes[1...]
        let decryptedBytes = encryptedBytes.map { $0 ^ encryptionKey }
        let decryptedData = Data(decryptedBytes)
        
        return UIImage(data: decryptedData)
    }
}
