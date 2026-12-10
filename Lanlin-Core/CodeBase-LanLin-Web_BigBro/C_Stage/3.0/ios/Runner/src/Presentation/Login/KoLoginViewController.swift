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
        btn.sizeToFit()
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
        let iv = UIImageView(image: UIImage(systemName: "chevron.right.circle.fill"))
        iv.tintColor = UIColor(red: 33/255.0, green: 150/255.0, blue: 243/255.0, alpha: 1.0)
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
        let iv = UIImageView(image: UIImage(systemName: "bolt.circle.fill"))
        iv.tintColor = .white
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
        
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { granted, error in
            DispatchQueue.main.async {
                UIApplication.shared.applicationIconBadgeNumber = 0
            }
        }
        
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
        let center = NotificationCenter.default
        
        let inviteCodeName = Notification.Name(rawValue: "GetInviteCode")
        center.addObserver(self, selector: #selector(ko_onInviteCode), name: inviteCodeName, object: nil)
        
        let backgroundName = UIApplication.didEnterBackgroundNotification
        center.addObserver(self, selector: #selector(ko_onBackground), name: backgroundName, object: nil)
        
        let foregroundName = UIApplication.willEnterForegroundNotification
        center.addObserver(self, selector: #selector(ko_onForeground), name: foregroundName, object: nil)
        
        let keyboardShowName = UIResponder.keyboardWillShowNotification
        center.addObserver(self, selector: #selector(ko_keyboardWillShow), name: keyboardShowName, object: nil)
        
        let keyboardHideName = UIResponder.keyboardWillHideNotification
        center.addObserver(self, selector: #selector(ko_keyboardWillHide), name: keyboardHideName, object: nil)
    }
    
    func ko_checkPasteboard() {
        let hasSuperview = (self.view.superview != nil)
        let codeAreaVisible = !ko_codeArea.isHidden
        let hasSize = !CGSizeEqualToSize(.zero, ko_codeArea.bounds.size)
        let alreadyChecked = ko_hasCheckPasteboard
        
        if !hasSuperview || !codeAreaVisible || !hasSize || alreadyChecked {
            return
        }
        
        ko_hasCheckPasteboard = true
        
        let hasStrings = UIPasteboard.general.hasStrings
        if !hasStrings {
            return
        }
        
        let pasteText = UIPasteboard.general.string
        let textLength = pasteText?.count ?? 0
        
        if textLength == 6 {
            ko_codeTextField.text = pasteText
            let filledMsg = "The content of the clipboard has been filled in.".ko_localized
            SVProgressHUD.showInfo(withStatus: filledMsg)
            
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                let networkOk = self.ko_netReachable
                let keychain = KoDependencyContainer.default.ko_keychain
                let lastId = keychain.ko_read(key: "lastLoginId")
                
                if networkOk && lastId == nil {
                    self.ko_handleStartTapped()
                }
            }
        } else {
            let invalidMsg = "The content of the clipboard is not an invitation code.".ko_localized
            SVProgressHUD.showInfo(withStatus: invalidMsg)
        }
    }
    
    @objc func ko_keyboardWillShow(_ notification: Notification) {
        let userInfo = notification.userInfo
        if userInfo == nil {
            return
        }
        
        let frameValue = userInfo![UIResponder.keyboardFrameEndUserInfoKey] as? CGRect
        if frameValue == nil {
            return
        }
        
        let durationValue = userInfo![UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval
        if durationValue == nil {
            return
        }
        
        let keyboardHeight = frameValue!.height
        let animDuration = durationValue!
        
        UIView.animate(withDuration: animDuration) {
            self.view.transform = CGAffineTransform(translationX: 0, y: -keyboardHeight / 2)
        }
    }
    
    @objc func ko_keyboardWillHide(_ notification: Notification) {
        let userInfo = notification.userInfo
        if userInfo == nil {
            return
        }
        
        let durationValue = userInfo![UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval
        if durationValue == nil {
            return
        }
        
        UIView.animate(withDuration: durationValue!) {
            self.view.transform = .identity
        }
    }
    
    
    @objc func ko_onInviteCode(_ n: NSNotification) {
        let userInfo = n.userInfo
        if userInfo == nil {
            return
        }
        
        let codeValue = userInfo!["code"] as? String
        if codeValue == nil {
            return
        }
        
        let codeLength = codeValue!.count
        if codeLength > 0 {
            ko_codeTextField.text = codeValue
        }
    }
    
    @objc func ko_onBackground(_ n: NSNotification) {
        ko_hasCheckPasteboard = false
    }
    
    @objc func ko_onForeground(_ n: NSNotification) {
        ko_checkPasteboard()
    }
    
    private func ko_setupUI() {
        ko_setupUILayout()
        ko_setupUITargets()
        ko_setupUIVisibility()
    }
    
    /// Setup UI layout
    private func ko_setupUILayout() {
        view.backgroundColor = .white
        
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
    }
    
    /// Setup UI targets
    private func ko_setupUITargets() {
        ko_startButton.addTarget(self, action: #selector(ko_handleStartTapped), for: .touchUpInside)
        ko_switchOtherArea.addTarget(self, action: #selector(ko_handleNextTapped), for: .touchUpInside)
        ko_fastArea.addTarget(self, action: #selector(ko_handleFastTapped), for: .touchUpInside)
        ko_switchBackArea.addTarget(self, action: #selector(ko_handleBackTapped), for: .touchUpInside)
    }
    
    /// Setup UI visibility
    private func ko_setupUIVisibility() {
        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        ko_welcomeLabel.isHidden = true
    }
    
    private func ko_setupTapToDismissKeyboard() {
        let tapGesture = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        tapGesture.cancelsTouchesInView = false
        view.addGestureRecognizer(tapGesture)
    }
    
    @objc private func ko_dismissKeyboard() {
        view.endEditing(true)
    }
    
    @objc private func ko_handleStartTapped() {
        let inputText = ko_codeTextField.text
        let textLength = inputText?.count ?? 0
        
        if textLength <= 0 {
            let message = "Please fill in your invitation code".ko_localized
            SVProgressHUD.showInfo(withStatus: message)
            return
        }
        
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = inputText
        SVProgressHUD.show()
        
        ko_viewModel.ko_performManualLogin(inviteCode: inputText) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_updateInviteUi() {
        ko_prepareUIState()
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            self.ko_checkPasteboard()
            
            let networkUnavailable = !self.ko_netReachable
            if networkUnavailable {
                self.ko_showNetworkAlert()
            }
        }
        
        let showInvite = KoApp.default.ko_showInvite
        let isNewUser = !ko_showFastEntry
        let isReviewModeForNewUser = showInvite && isNewUser
        
        if isReviewModeForNewUser {
            ko_configureReviewNewUserUI()
        } else {
            ko_configureNormalUI()
        }
    }
    
    /// Prepare UI state
    private func ko_prepareUIState() {
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = false
        ko_fastArea.isHidden = true
        
        let forceShow = KoApp.default.ko_forceShowOtherMethod
        let hasFastEntry = ko_showFastEntry
        let switchOtherVisibility = (forceShow == true) || hasFastEntry
        ko_switchOtherArea.isHidden = !switchOtherVisibility
    }
    
    /// Configure review new user UI
    private func ko_configureReviewNewUserUI() {
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = true
        ko_welcomeLabel.isHidden = false
        ko_fastArea.isHidden = false
        ko_switchOtherArea.isHidden = true
        ko_switchBackArea.isHidden = true
    }
    
    /// Configure normal UI
    private func ko_configureNormalUI() {
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = false
        ko_welcomeLabel.isHidden = true
        ko_fastArea.isHidden = true
        ko_switchBackArea.isHidden = true
        
        let forceShow = (KoApp.default.ko_forceShowOtherMethod == true)
        let hasFastEntry = ko_showFastEntry
        let shouldShowOther = forceShow || hasFastEntry
        ko_switchOtherArea.isHidden = !shouldShowOther
    }
    
    
    @objc private func ko_handleNextTapped() {
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        ko_welcomeLabel.isHidden = true
        ko_fastArea.isHidden = false
        ko_switchBackArea.isHidden = false
        KoApp.default.ko_inviteCode = nil
    }
    
    
    @objc private func ko_handleBackTapped() {
        ko_codeArea.isHidden = false
        ko_switchOtherArea.isHidden = false
        ko_fastArea.isHidden = true
        ko_switchBackArea.isHidden = true
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleFastTapped() {
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = nil
        SVProgressHUD.show()
        
        ko_viewModel.ko_performManualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_showLoginMessage(_ message: String) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        
        let okTitle = "OK".ko_localized
        let okAction = UIAlertAction(title: okTitle, style: .default)
        alert.addAction(okAction)
        
        present(alert, animated: true)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        ko_indicatorView.startAnimating()
        
        let defaults = UserDefaults.standard
        let shouldDirectToC = defaults.bool(forKey: "toC")
        
        if shouldDirectToC {
            ko_handleDirectToCMode()
        } else {
            ko_handleNormalAutoLogin()
        }
    }
    
    /// Handle direct to C mode
    private func ko_handleDirectToCMode() {
        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            let appDelegate = UIApplication.shared.delegate as? AppDelegate
            if appDelegate == nil {
                return
            }
            
            let webVC = KoWebViewController()
            let navVC = KoBaseNavigationController(rootViewController: webVC)
            appDelegate!.window?.rootViewController = navVC
            appDelegate!.window?.makeKeyAndVisible()
        }
    }
    
    /// Handle normal auto login
    private func ko_handleNormalAutoLogin() {
        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        
        ko_viewModel.ko_performAutoLogin { [weak self] data in
            guard let self = self else { return }
            
            self.ko_indicatorView.stopAnimating()
            
            let resultValue = data["result"] as? Bool
            let success = resultValue ?? false
            if !success {
                KoDependencyContainer.default.ko_userRepository.ko_clearUser()
                self.ko_onFirstStart()
            }
            
            var modifiedData = data
            modifiedData["autoLogin"] = true
            self.ko_handleLoginResp(modifiedData)
        }
    }
    
    
    @objc func ko_onFirstStart() {
        ko_indicatorView.startAnimating()
        
        let configService = ko_container.ko_configService
        configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            self.ko_indicatorView.stopAnimating()
            
            if success {
                self.ko_updateInviteUi()
            } else {
                let networkAvailable = self.ko_netReachable
                if networkAvailable {
                    let message = "No Internet Connection".ko_localized
                    SVProgressHUD.showInfo(withStatus: message)
                } else {
                    self.ko_showNetworkAlert()
                }
            }
        }
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
        let resultValue = data["result"] as? Bool
        let success = resultValue ?? false
        
        if success {
            ko_processSuccessfulLogin(data: data)
        } else {
            ko_processFailedLogin(data: data)
        }
    }
    
    /// Process successful login
    private func ko_processSuccessfulLogin(data: [String: Any]) {
        SVProgressHUD.dismiss()
        
        let appDelegate = UIApplication.shared.delegate as? AppDelegate
        if appDelegate == nil {
            return
        }
        
        let navigationType = ko_determineNavigationType()
        ko_performNavigation(type: navigationType, delegate: appDelegate!)
        ko_handleInviteCodeBinding()
    }
    
    /// Determine navigation type
    private func ko_determineNavigationType() -> String {
        let strategy = KoApp.default.ko_strategy
        let isReviewPkg = strategy?["isReviewPkg"] as? Bool
        
        if isReviewPkg == true {
            return "reviewPkg"
        } else {
            return "normal"
        }
    }
    
    /// Perform navigation
    private func ko_performNavigation(type: String, delegate: AppDelegate) {
        let isReviewPkg = (type == "reviewPkg")
        
        if isReviewPkg {
            delegate.changeRootViewController()
        } else {
            ko_navigateToWebView(delegate: delegate)
        }
    }
    
    /// Navigate to web view
    private func ko_navigateToWebView(delegate: AppDelegate) {
        let defaults = UserDefaults.standard
        defaults.removeObject(forKey: "toC")
        
        let webVC = KoWebViewController()
        let navVC = KoBaseNavigationController(rootViewController: webVC)
        delegate.window?.rootViewController = navVC
        delegate.window?.makeKeyAndVisible()
        
        let keychain = KoDependencyContainer.default.ko_keychain
        let userId = KoApp.default.ko_userId
        keychain.ko_save(value: userId, key: "lastLoginId")
    }
    
    /// Handle invite code binding
    private func ko_handleInviteCodeBinding() {
        let inviteCode = KoApp.default.ko_inviteCode
        let codeLength = inviteCode?.count ?? 0
        let hasCode = (codeLength > 0)
        
        if hasCode {
            let params = ["code": inviteCode!]
            ko_container.ko_authService.ko_bindInviteCode(parameters: params) { _ in }
        }
    }
    
    /// Process failed login
    private func ko_processFailedLogin(data: [String: Any]) {
        KoApp.default.ko_inviteCode = nil
        
        let autoLoginValue = data["autoLogin"] as? Bool
        let isAutoLogin = autoLoginValue ?? false
        if isAutoLogin {
            SVProgressHUD.dismiss()
            ko_checkPasteboard()
            return
        }
        
        let networkAvailable = ko_netReachable
        if networkAvailable {
            ko_handleNetworkAvailableFailure(data: data)
        } else {
            SVProgressHUD.dismiss()
            ko_showNetworkAlert()
        }
    }
    
    /// Handle network available failure
    private func ko_handleNetworkAvailableFailure(data: [String: Any]) {
        let errorMessage = data["msg"] as? String
        let messageLength = errorMessage?.count ?? 0
        let hasMessage = (messageLength > 0)
        
        if hasMessage {
            ko_translateAndShowError(message: errorMessage!)
        } else {
            SVProgressHUD.dismiss()
            let fallbackMsg = "No Internet Connection".ko_localized
            SVProgressHUD.showInfo(withStatus: fallbackMsg)
        }
    }
    
    /// Translate and show error
    private func ko_translateAndShowError(message: String) {
        ko_viewModel.ko_googleTranslate(message) { [weak self] translatedMsg in
            guard let self = self else { return }
            
            SVProgressHUD.dismiss()
            
            let translatedLength = translatedMsg?.count ?? 0
            let hasTranslation = (translatedLength > 0)
            let displayMessage = hasTranslation ? translatedMsg! : message
            self.ko_showLoginMessage(displayMessage)
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        let existingAlert = ko_netAlert
        if existingAlert != nil {
            existingAlert!.dismiss(animated: true)
        }
        
        let titleText = "No Network Connection".ko_localized
        let messageText = "No network connection. Please check your internet settings.".ko_localized
        let alert = UIAlertController(title: titleText, message: messageText, preferredStyle: .alert)
        
        let cancelTitle = "Cancel".ko_localized
        let cancelAction = UIAlertAction(title: cancelTitle, style: .cancel)
        alert.addAction(cancelAction)
        
        let settingsTitle = "Open Settings".ko_localized
        let settingsAction = UIAlertAction(title: settingsTitle, style: .default) { _ in
            let settingsURLString = UIApplication.openSettingsURLString
            let settingsURL = URL(string: settingsURLString)
            
            if settingsURL != nil {
                UIApplication.shared.open(settingsURL!)
            }
        }
        alert.addAction(settingsAction)
        
        present(alert, animated: true)
        ko_netAlert = alert
    }
    
    /// 检查网络可用性
    fileprivate func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else {
                return
            }
            
            DispatchQueue.main.async {
                let pathStatus = path.status
                let isSatisfied = (pathStatus == .satisfied)
                
                if isSatisfied {
                    self.ko_onceHasNetwork = true
                    self.ko_netReachable = true
                    
                    let existingAlert = self.ko_netAlert
                    if existingAlert != nil {
                        existingAlert!.dismiss(animated: true)
                        self.ko_netAlert = nil
                    }
                    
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
