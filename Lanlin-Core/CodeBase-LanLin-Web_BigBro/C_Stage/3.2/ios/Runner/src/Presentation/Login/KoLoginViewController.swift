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

@objcMembers public class KoLoginViewController: UIViewController {
    private let ko_container = KoDependencyContainer.default
    private let ko_viewModel = KoLoginViewModel()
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
    
    private let ko_codeArea: UIView = {
        let v = UIView()
        v.backgroundColor = UIColor(red: 242/255.0, green: 248/255.0, blue: 255/255.0, alpha: 1.0)
        v.layer.cornerRadius = 27
        v.layer.masksToBounds = true
        return v
    } ()
    
    private let ko_codeTextField: UITextField = {
        let tf = UITextField()
        tf.attributedPlaceholder = NSAttributedString(string: KoStringUtil.ko_localized(text: "Invitation Code"), attributes: [.foregroundColor: UIColor.black.withAlphaComponent(0.4), .font: UIFont.systemFont(ofSize: 16, weight: .semibold)])
        tf.textColor = UIColor.black
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        tf.borderStyle = .none
        return tf
    }()
    
    private let ko_startButton: UIButton = {
        let btn = UIButton(type: .custom)
        btn.setTitle(KoStringUtil.ko_localized(text: "Start"), for: .normal)
        btn.titleLabel?.font = .systemFont(ofSize: 18, weight: .semibold)
        btn.contentEdgeInsets = UIEdgeInsets.init(top: 0, left: 20, bottom: 0, right: 20)
        btn.setTitleColor(.white, for: .normal)
        btn.layer.cornerRadius = 17
        btn.backgroundColor = UIColor(red: 33/255.0, green: 150/255.0, blue: 243/255.0, alpha: 1.0)
        btn.sizeToFit()
        return btn
    }()
    
    private let ko_switchOtherArea: UIButton = {
        let v = UIButton()
        return v
    } ()
    
    private let ko_switchOtherText: UILabel = {
        let tf = UILabel()
        tf.text = KoStringUtil.ko_localized(text: "Select Other")
        tf.textColor = UIColor(red: 64/255.0, green: 64/255.0, blue: 64/255.0, alpha: 1.0)
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        return tf
    }()
    
    private let ko_switchOtherIcon: UIImageView = {
        let iv = UIImageView(image: UIImage(systemName: "chevron.right.circle.fill"))
        iv.tintColor = UIColor(red: 33/255.0, green: 150/255.0, blue: 243/255.0, alpha: 1.0)
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()
    
    private let ko_welcomeLabel: UILabel = {
        let lb = UILabel()
        lb.text = KoStringUtil.ko_localized(text: "Ready? Let's go!")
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
        let iv = UIImageView(image: UIImage(systemName: "bolt.circle.fill"))
        iv.tintColor = .white
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()
    
    private let ko_fastLabel: UILabel = {
        let lb = UILabel()
        lb.text = KoStringUtil.ko_localized(text: "Start")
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
        tf.text = KoStringUtil.ko_localized(text: "Invitation Code")
        tf.textColor = UIColor(red: 64/255.0, green: 64/255.0, blue: 64/255.0, alpha: 1.0)
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        return tf
    }()
    
    private let ko_switchBackIcon: UIImageView = {
        let iv = UIImageView(image: UIImage(systemName: "chevron.left.circle.fill"))
        iv.tintColor = UIColor(red: 33/255.0, green: 150/255.0, blue: 243/255.0, alpha: 1.0)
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
    
    public override func viewDidLoad() {
        super.viewDidLoad()
        if KoDependencyContainer.default.ko_keychain.ko_read(key: "lastLoginId") != nil {
            ko_showFastEntry = true
        }
        ko_setupUI()
        ko_setupTapToDismissKeyboard()
        ko_observeNotification()
        
        ko_container.ko_configService.ko_getConfig { _ in
            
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
    
    public override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {
            self.ko_checkPasteboard()
        }
    }
    
    deinit {
        NotificationCenter.default.removeObserver(self)
    }
    
    func ko_observeNotification() {
        let observers: [(Selector, Notification.Name)] = [
            (#selector(ko_onInviteCode), Notification.Name(rawValue: "GetInviteCode")),
            (#selector(ko_onBackground), UIApplication.didEnterBackgroundNotification),
            (#selector(ko_onForeground), UIApplication.willEnterForegroundNotification),
            (#selector(ko_keyboardWillShow), UIResponder.keyboardWillShowNotification),
            (#selector(ko_keyboardWillHide), UIResponder.keyboardWillHideNotification)
        ]
        
        for (selector, name) in observers {
            NotificationCenter.default.addObserver(self, selector: selector, name: name, object: nil)
        }
    }
    
    func ko_checkPasteboard() {
        guard self.view.superview != nil,
              !ko_codeArea.isHidden,
              !CGSizeEqualToSize(.zero, ko_codeArea.bounds.size),
              !ko_hasCheckPasteboard else {
            return
        }
        
        ko_hasCheckPasteboard = true
        
        guard UIPasteboard.general.hasStrings,
              let clipboardText = UIPasteboard.general.string else {
            return
        }
        
        switch clipboardText.count {
        case 6:
            ko_codeTextField.text = clipboardText
            SVProgressHUD.showInfo(withStatus: KoStringUtil.ko_localized(text: "The content of the clipboard has been filled in."))
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
                guard let self = self,
                      self.ko_netReachable,
                      KoDependencyContainer.default.ko_keychain.ko_read(key: "lastLoginId") == nil else {
                    return
                }
                self.ko_handleStartTapped()
            }
        default:
            SVProgressHUD.showInfo(withStatus: KoStringUtil.ko_localized(text: "The content of the clipboard is not an invitation code."))
        }
    }
    
    @objc func ko_keyboardWillShow(_ notification: Notification) {
        guard let userInfo = notification.userInfo else { return }
        
        if let keyboardFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect {
            let offsetY = -keyboardFrame.height / 2
            let animDuration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval ?? 0.25
            
            UIView.animate(withDuration: animDuration) { [weak self] in
                self?.view.transform = CGAffineTransform(translationX: 0, y: offsetY)
            }
        }
    }
    
    @objc func ko_keyboardWillHide(_ notification: Notification) {
        let userInfo = notification.userInfo ?? [:]
        let animDuration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval ?? 0.25
        
        UIView.animate(withDuration: animDuration) { [weak self] in
            self?.view.transform = .identity
        }
    }
    
    
    @objc func ko_onInviteCode(_ n: NSNotification) {
        guard let userInfo = n.userInfo,
              let code = userInfo["code"] as? String,
              !code.isEmpty else {
            return
        }
        ko_codeTextField.text = code
    }
    
    @objc func ko_onBackground(_ n: NSNotification) {
        ko_hasCheckPasteboard = false
    }
    
    @objc func ko_onForeground(_ n: NSNotification) {
        ko_checkPasteboard()
    }
    
    private func ko_setupUI() {
        view.backgroundColor = .white
        
        ko_setupBackgroundAndIndicator()
        ko_setupCodeInputArea()
        ko_setupSwitchControls()
        ko_setupButtonTargets()
        ko_setupInitialVisibility()
    }
    
    /// 配置背景和加载指示器
    private func ko_setupBackgroundAndIndicator() {
        view.addSubview(ko_backgroundImageView)
        ko_backgroundImageView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        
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
    }
    
    /// 配置邀请码输入区域
    private func ko_setupCodeInputArea() {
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
            make.right.equalTo(ko_startButton.snp.left).offset(-10)
        }
        
        ko_startButton.snp.makeConstraints { make in
            make.centerY.equalToSuperview()
            make.right.equalToSuperview().offset(-10)
            make.height.equalTo(34)
            make.width.equalTo(ko_startButton.bounds.size.width)
        }
    }
    
    /// 配置切换控制区域
    private func ko_setupSwitchControls() {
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
    }
    
    /// 配置按钮事件
    private func ko_setupButtonTargets() {
        let buttonActions: [(UIControl, Selector)] = [
            (ko_startButton, #selector(ko_handleStartTapped)),
            (ko_fastArea, #selector(ko_handleFastTapped)),
            (ko_switchOtherArea, #selector(ko_handleNextTapped)),
            (ko_switchBackArea, #selector(ko_handleBackTapped))
        ]
        
        for (button, action) in buttonActions {
            button.addTarget(self, action: action, for: .touchUpInside)
        }
    }
    
    /// 设置初始可见性
    private func ko_setupInitialVisibility() {
        let hiddenViews = [ko_contentView, ko_codeArea, ko_switchOtherArea, ko_welcomeLabel]
        hiddenViews.forEach { $0.isHidden = true }
    }
    
    private func ko_setupTapToDismissKeyboard() {
        let gestureRecognizer = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        gestureRecognizer.cancelsTouchesInView = false
        view.addGestureRecognizer(gestureRecognizer)
    }
    
    @objc private func ko_dismissKeyboard() {
        let shouldEnd = true
        view.endEditing(shouldEnd)
    }
    
    @objc private func ko_handleStartTapped() {
        let inviteCode = ko_codeTextField.text ?? ""
        guard !inviteCode.isEmpty else {
            SVProgressHUD.showInfo(withStatus: KoStringUtil.ko_localized(text: "Please fill in your invitation code"))
            return
        }
        
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = inviteCode
        SVProgressHUD.show()
        
        ko_viewModel.ko_performManualLogin(inviteCode: inviteCode) { [weak self] result in
            self?.ko_handleLoginResp(result)
        }
    }
    
    private func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }
        
        // 审核模式仅对首次安装用户生效（没有进入过B面）
        let isReviewMode = KoApp.default.ko_showInvite
        let isNewUser = !ko_showFastEntry
        let shouldShowReviewUI = isReviewMode && isNewUser
        
        if shouldShowReviewUI {
            // 审核模式 + 首次安装用户：只展示快速登录入口 + 欢迎文案
            let visibleViews = [ko_contentView, ko_welcomeLabel, ko_fastArea]
            visibleViews.forEach { $0.isHidden = false }
            
            let hiddenViews = [ko_codeArea, ko_switchOtherArea, ko_switchBackArea]
            hiddenViews.forEach { $0.isHidden = true }
        } else {
            // 非审核模式 或 老用户：正常展示邀请码登录入口
            let visibleViews = [ko_contentView, ko_codeArea]
            visibleViews.forEach { $0.isHidden = false }
            
            let hiddenViews = [ko_welcomeLabel, ko_fastArea, ko_switchBackArea]
            hiddenViews.forEach { $0.isHidden = true }
            
            // "切换其他方式" 按钮：配置强制显示 或 有历史登录记录时显示
            let forceShow = (KoApp.default.ko_forceShowOtherMethod == true)
            let hasHistory = ko_showFastEntry
            ko_switchOtherArea.isHidden = !(forceShow || hasHistory)
        }
    }
    
    @objc private func ko_handleNextTapped() {
        let hiddenViews = [ko_codeArea, ko_switchOtherArea, ko_welcomeLabel]
        hiddenViews.forEach { $0.isHidden = true }
        
        ko_fastArea.isHidden = false
        ko_switchBackArea.isHidden = false
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleBackTapped() {
        let visibleViews = [ko_codeArea, ko_switchOtherArea]
        visibleViews.forEach { $0.isHidden = false }
        
        let hiddenViews = [ko_fastArea, ko_switchBackArea]
        hiddenViews.forEach { $0.isHidden = true }
        
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleFastTapped() {
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = nil
        SVProgressHUD.show()
        
        ko_viewModel.ko_performManualLogin(inviteCode: nil) { [weak self] response in
            self?.ko_handleLoginResp(response)
        }
    }
    
    private func ko_showLoginMessage(_ message: String) {
        let alertController = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        let okTitle = KoStringUtil.ko_localized(text: "OK")
        let okAction = UIAlertAction(title: okTitle, style: .default)
        alertController.addAction(okAction)
        present(alertController, animated: true, completion: nil)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        ko_indicatorView.startAnimating()
        
        let viewsToHide = [ko_contentView, ko_codeArea, ko_switchOtherArea]
        viewsToHide.forEach { $0.isHidden = true }
        
        let shouldDirectJump = UserDefaults.standard.bool(forKey: "toC")
        
        if shouldDirectJump {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
                guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
                let webVC = KoWebViewController()
                let navController = KoBaseNavigationController(rootViewController: webVC)
                appDelegate.window?.rootViewController = navController
                appDelegate.window?.makeKeyAndVisible()
            }
        } else {
            ko_viewModel.ko_performAutoLogin { [weak self] response in
                guard let self = self else { return }
                self.ko_indicatorView.stopAnimating()
                
                let loginSuccess = response["result"] as? Bool ?? false
                if !loginSuccess {
                    KoDependencyContainer.default.ko_userRepository.ko_clearUser()
                    self.ko_onFirstStart()
                }
                
                var modifiedResponse = response
                modifiedResponse["autoLogin"] = true
                self.ko_handleLoginResp(modifiedResponse)
            }
        }
    }
    
    @objc func ko_onFirstStart() {
        ko_indicatorView.startAnimating()
        
        ko_container.ko_configService.ko_getConfig { [weak self] configLoaded in
            guard let self = self else { return }
            
            defer {
                self.ko_indicatorView.stopAnimating()
            }
            
            if configLoaded {
                self.ko_updateInviteUi()
                return
            }
            
            switch self.ko_netReachable {
            case true:
                SVProgressHUD.showInfo(withStatus: KoStringUtil.ko_localized(text: "No Internet Connection"))
            case false:
                self.ko_showNetworkAlert()
            }
        }
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
        let loginSuccess = data["result"] as? Bool ?? false
        
        guard loginSuccess else {
            ko_handleLoginFailure(data)
            return
        }
        
        SVProgressHUD.dismiss()
        
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else {
            return
        }
        
        let isReviewMode = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool ?? false
        
        if isReviewMode {
            appDelegate.changeRootViewController()
        } else {
            UserDefaults.standard.removeObject(forKey: "toC")
            let webViewController = KoWebViewController()
            let navigationController = KoBaseNavigationController(rootViewController: webViewController)
            appDelegate.window?.rootViewController = navigationController
            appDelegate.window?.makeKeyAndVisible()
            KoDependencyContainer.default.ko_keychain.ko_save(value: KoApp.default.ko_userId, key: "lastLoginId")
        }
        
        if let inviteCode = KoApp.default.ko_inviteCode, !inviteCode.isEmpty {
            ko_container.ko_authService.ko_bindInviteCode(parameters: ["code": inviteCode]) { _ in }
        }
    }
    
    private func ko_handleLoginFailure(_ data: [String: Any]) {
        KoApp.default.ko_inviteCode = nil
        
        let isAutoLogin = data["autoLogin"] as? Bool ?? false
        if isAutoLogin {
            SVProgressHUD.dismiss()
            ko_checkPasteboard()
            return
        }
        
        guard ko_netReachable else {
            SVProgressHUD.dismiss()
            ko_showNetworkAlert()
            return
        }
        
        guard let errorMessage = data["msg"] as? String, !errorMessage.isEmpty else {
            SVProgressHUD.dismiss()
            SVProgressHUD.showInfo(withStatus: KoStringUtil.ko_localized(text: "No Internet Connection"))
            return
        }
        
        ko_viewModel.ko_googleTranslate(errorMessage) { [weak self] translatedMsg in
            SVProgressHUD.dismiss()
            let finalMessage = (translatedMsg?.isEmpty == false) ? translatedMsg! : errorMessage
            self?.ko_showLoginMessage(finalMessage)
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
        
        let alertTitle = KoStringUtil.ko_localized(text: "No Network Connection")
        let alertMessage = KoStringUtil.ko_localized(text: "No network connection. Please check your internet settings.")
        let alertController = UIAlertController(title: alertTitle, message: alertMessage, preferredStyle: .alert)
        
        let cancelTitle = KoStringUtil.ko_localized(text: "Cancel")
        let cancelAction = UIAlertAction(title: cancelTitle, style: .cancel, handler: nil)
        alertController.addAction(cancelAction)
        
        let settingsTitle = KoStringUtil.ko_localized(text: "Open Settings")
        let settingsAction = UIAlertAction(title: settingsTitle, style: .default) { _ in
            guard let settingsURL = URL(string: UIApplication.openSettingsURLString) else { return }
            UIApplication.shared.open(settingsURL, options: [:], completionHandler: nil)
        }
        alertController.addAction(settingsAction)
        
        present(alertController, animated: true, completion: nil)
        ko_netAlert = alertController
    }
    
    /// 检查网络可用性
    fileprivate func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        ko_monitor.pathUpdateHandler = { [weak self] networkPath in
            guard let self = self else { return }
            
            DispatchQueue.main.async { [weak self] in
                guard let self = self else { return }
                
                let isConnected = (networkPath.status == .satisfied)
                
                if isConnected {
                    self.ko_onceHasNetwork = true
                    self.ko_netReachable = true
                    self.ko_netAlert?.dismiss(animated: true)
                    self.ko_netAlert = nil
                    completion(true)
                } else {
                    self.ko_netReachable = false
                    completion(false)
                }
            }
        }
        
        let monitorQueue = DispatchQueue(label: "")
        ko_monitor.start(queue: monitorQueue)
    }
}
