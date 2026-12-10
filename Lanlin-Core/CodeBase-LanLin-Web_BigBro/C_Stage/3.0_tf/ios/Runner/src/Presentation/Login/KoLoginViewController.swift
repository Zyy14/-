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

public class KoLoginViewController: UIViewController {
    let ko_container = KoDependencyContainer.default
    var ko_viewModel = KoLoginViewModel()
    let ko_backgroundImageView: UIImageView = {
        let iv = UIImageView(image: UIImage(named: KoApp.default.ko_launchBgName))
        iv.contentMode = .scaleAspectFill
        return iv
    }()
    
    let ko_indicatorView: UIActivityIndicatorView = {
        let v = UIActivityIndicatorView(style: .gray)
        v.color = UIColor(red: 0x2b / 255.0, green: 0x91 / 255.0, blue: 0xf9 / 255.0, alpha: 1)
        v.startAnimating()
        return v;
    }()
    
    let ko_contentView: UIView = {
        let v = UIView()
        v.layer.cornerRadius = 20
        v.backgroundColor = .white
        v.layer.borderWidth = 2
        v.layer.borderColor = UIColor(red: 0x30 / 255.0, green: 0xA3 / 255.0, blue: 0xFF / 255.0, alpha: 1).cgColor
        return v
    } ()
    
    let ko_codeArea: UIView = {
        let v = UIView()
        v.backgroundColor = UIColor(red: 242/255.0, green: 248/255.0, blue: 255/255.0, alpha: 1.0)
        v.layer.cornerRadius = 27
        v.layer.masksToBounds = true
        return v
    } ()
    
    let ko_codeTextField: UITextField = {
        let tf = UITextField()
        tf.attributedPlaceholder = NSAttributedString(string: "Invitation Code".ko_localized, attributes: [.foregroundColor: UIColor.black.withAlphaComponent(0.4), .font: UIFont.systemFont(ofSize: 16, weight: .semibold)])
        tf.textColor = UIColor.black
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        tf.borderStyle = .none
        return tf
    }()
    
    let ko_startButton: UIButton = {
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
    
    let ko_switchOtherArea: UIButton = {
        let v = UIButton()
        return v
    } ()
    
    let ko_switchOtherText: UILabel = {
        let tf = UILabel()
        tf.text = "Select Other".ko_localized
        tf.textColor = UIColor(red: 64/255.0, green: 64/255.0, blue: 64/255.0, alpha: 1.0)
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        return tf
    }()
    
    let ko_switchOtherIcon: UIImageView = {
        let iv = UIImageView(image: UIImage(systemName: "chevron.right.circle.fill"))
        iv.tintColor = UIColor(red: 33/255.0, green: 150/255.0, blue: 243/255.0, alpha: 1.0)
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()
    
    let ko_welcomeLabel: UILabel = {
        let lb = UILabel()
        lb.text = "Ready? Let's go!".ko_localized
        lb.textColor = UIColor(red: 64/255.0, green: 64/255.0, blue: 64/255.0, alpha: 1.0)
        lb.font = UIFont.systemFont(ofSize: 18, weight: .semibold)
        lb.textAlignment = .center
        lb.isHidden = true
        return lb
    }()
    
    let ko_fastArea: UIButton = {
        let btn = UIButton()
        btn.backgroundColor = UIColor(red: 33/255.0, green: 150/255.0, blue: 243/255.0, alpha: 1.0)
        btn.isHidden = true
        btn.layer.cornerRadius = 27
        btn.layer.masksToBounds = true
        return btn
    } ()
    
    let ko_fastContentView: UIView = {
        return UIView()
    }()
    
    let ko_fastIcon: UIImageView = {
        let iv = UIImageView(image: UIImage(systemName: "bolt.circle.fill"))
        iv.tintColor = .white
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()
    
    let ko_fastLabel: UILabel = {
        let lb = UILabel()
        lb.text = "Start".ko_localized
        lb.textColor = .white
        lb.font = UIFont.systemFont(ofSize: 18, weight: .bold)
        return lb
    }()
    
    let ko_switchBackArea: UIButton = {
        let v = UIButton()
        v.isHidden = true
        return v
    } ()
    
    let ko_switchBackText: UILabel = {
        let tf = UILabel()
        tf.text = "Invitation Code".ko_localized
        tf.textColor = UIColor(red: 64/255.0, green: 64/255.0, blue: 64/255.0, alpha: 1.0)
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        return tf
    }()
    
    let ko_switchBackIcon: UIImageView = {
        let iv = UIImageView(image: UIImage(systemName: "chevron.left.circle.fill"))
        iv.tintColor = UIColor(red: 33/255.0, green: 150/255.0, blue: 243/255.0, alpha: 1.0)
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()
    
    var ko_hasCheckPasteboard = false
    var ko_showFastEntry = false
    var ko_netAlert: UIAlertController?
    var ko_handleFirstEnter = false
    
    private lazy var ko_uiManager: KoLoginViewControllerUIManager = {
        return KoLoginViewControllerUIManager(viewController: self)
    }()
    
    private lazy var ko_loginHandler: KoLoginViewControllerLoginHandler = {
        return KoLoginViewControllerLoginHandler(viewController: self)
    }()
    
    public override func viewDidLoad() {
        super.viewDidLoad()
        ko_initializeFastEntryFlag()
        ko_setupUI()
        ko_setupTapToDismissKeyboard()
        ko_observeNotification()
        ko_requestNotificationPermission()
        ko_loadInitialConfig()
        ko_setupNetworkMonitoring()
        ko_scheduleUIFallback()
    }
    
    private func ko_configHUD() {
        SVProgressHUD.setDefaultMaskType(.black)
        SVProgressHUD.setDefaultStyle(.dark)
        SVProgressHUD.setMinimumDismissTimeInterval(1)
        SVProgressHUD.setMaximumDismissTimeInterval(2)
    }
    
    /// 初始化快速登录标志
    private func ko_initializeFastEntryFlag() {
        let storageKey = "lastLoginId"
        let hasLastLogin = KoKeychain.ko_read(key: storageKey) != nil
        ko_showFastEntry = hasLastLogin
    }
    
    /// 请求通知权限
    private func ko_requestNotificationPermission() {
        let center = UNUserNotificationCenter.current()
        let options: UNAuthorizationOptions = [.alert, .sound]
        center.requestAuthorization(options: options) { granted, error in
            DispatchQueue.main.async {
                let badgeNumber = 0
                UIApplication.shared.applicationIconBadgeNumber = badgeNumber
            }
        }
    }
    
    /// 加载初始配置
    private func ko_loadInitialConfig() {
        ko_container.ko_configService.ko_getConfig { _ in }
    }
    
    /// 设置网络监听
    private func ko_setupNetworkMonitoring() {
        ko_viewModel.ko_onNetworkStatusChanged = { [weak self] isReachable in
            guard let self = self else { return }
            self.ko_handleNetworkChange(isReachable)
        }
        ko_viewModel.ko_startNetworkMonitoring()
    }
    
    /// 处理网络状态变化
    private func ko_handleNetworkChange(_ reachable: Bool) {
        guard !ko_handleFirstEnter else { return }
        
        if reachable {
            ko_handleFirstEnter = true
            ko_autoLoginIfNeeded()
        } else {
            let hadNetworkBefore = ko_viewModel.ko_hasEverHadNetwork()
            if hadNetworkBefore {
                let delay = 1.0
                DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
                    guard let self = self else { return }
                    let stillNoNetwork = !self.ko_viewModel.ko_getCurrentNetworkStatus()
                    if stillNoNetwork {
                        self.ko_showNetworkAlert()
                    }
                }
            }
        }
    }
    
    /// 调度UI回退
    private func ko_scheduleUIFallback() {
        let timeout = 10.0
        DispatchQueue.main.asyncAfter(deadline: .now() + timeout) { [weak self] in
            guard let self = self else { return }
            let isLoading = self.ko_contentView.isHidden
            if isLoading {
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
        let observers: [(Notification.Name, Selector)] = [
            (Notification.Name(rawValue: "GetInviteCode"), #selector(ko_onInviteCode)),
            (UIApplication.didEnterBackgroundNotification, #selector(ko_onBackground)),
            (UIApplication.willEnterForegroundNotification, #selector(ko_onForeground)),
            (UIResponder.keyboardWillShowNotification, #selector(ko_keyboardWillShow)),
            (UIResponder.keyboardWillHideNotification, #selector(ko_keyboardWillHide))
        ]
        observers.forEach { name, selector in
            center.addObserver(self, selector: selector, name: name, object: nil)
        }
    }
    
    func ko_checkPasteboard() {
        guard ko_shouldCheckPasteboard() else { return }
        
        ko_hasCheckPasteboard = true
        
        guard let validationResult = ko_viewModel.ko_validatePasteboardContent() else {
            return
        }
        
        if validationResult.isEmpty {
            let errorMsg = "The content of the clipboard is not an invitation code.".ko_localized
            SVProgressHUD.showInfo(withStatus: errorMsg)
        } else {
            ko_handleValidPasteboardCode(validationResult)
        }
    }
    
    /// 检查是否应该检测剪贴板
    private func ko_shouldCheckPasteboard() -> Bool {
        let conditions = [
            view.superview != nil,
            !ko_codeArea.isHidden,
            !CGSizeEqualToSize(.zero, ko_codeArea.bounds.size),
            !ko_hasCheckPasteboard
        ]
        return conditions.allSatisfy { $0 }
    }
    
    /// 处理有效的剪贴板代码
    private func ko_handleValidPasteboardCode(_ code: String) {
        ko_codeTextField.text = code
        let successMsg = "The content of the clipboard has been filled in.".ko_localized
        SVProgressHUD.showInfo(withStatus: successMsg)
        
        let autoSubmitDelay = 0.3
        DispatchQueue.main.asyncAfter(deadline: .now() + autoSubmitDelay) { [weak self] in
            guard let self = self else { return }
            let hasNetwork = self.ko_viewModel.ko_getCurrentNetworkStatus()
            let isFirstLogin = KoKeychain.ko_read(key: "lastLoginId") == nil
            if hasNetwork && isFirstLogin {
                self.ko_handleStartTapped()
            }
        }
    }
    
    @objc func ko_keyboardWillShow(_ notification: Notification) {
        let info = notification.userInfo
        let frameKey = UIResponder.keyboardFrameEndUserInfoKey
        let durationKey = UIResponder.keyboardAnimationDurationUserInfoKey
        
        guard let userInfo = info,
              let frame = userInfo[frameKey] as? CGRect,
              let animDuration = userInfo[durationKey] as? TimeInterval else {
            return
        }
        
        let height = frame.height
        let offsetRatio = 2.0
        let offset = height / offsetRatio
        let xTranslation = 0.0
        let yTranslation = -offset
        
        UIView.animate(withDuration: animDuration) { [weak self] in
            guard let self = self else { return }
            self.view.transform = CGAffineTransform(translationX: xTranslation, y: yTranslation)
        }
    }
    
    @objc func ko_keyboardWillHide(_ notification: Notification) {
        let info = notification.userInfo
        let durationKey = UIResponder.keyboardAnimationDurationUserInfoKey
        
        guard let userInfo = info,
              let animDuration = userInfo[durationKey] as? TimeInterval else {
            return
        }
        
        let identityTransform = CGAffineTransform.identity
        UIView.animate(withDuration: animDuration) { [weak self] in
            guard let self = self else { return }
            self.view.transform = identityTransform
        }
    }
    
    
    @objc func ko_onInviteCode(_ n: NSNotification) {
        let codeKey = "code"
        let info = n.userInfo
        guard let code = info?[codeKey] as? String else { return }
        
        let minLength = 1
        let isValid = code.count >= minLength
        if isValid {
            ko_codeTextField.text = code
        }
    }
    
    @objc func ko_onBackground(_ n: NSNotification) {
        let shouldReset = true
        if shouldReset {
            ko_hasCheckPasteboard = false
        }
    }
    
    @objc func ko_onForeground(_ n: NSNotification) {
        let actions = [ko_checkPasteboard]
        actions.forEach { $0() }
    }
    
    private func ko_setupUI() {
        ko_uiManager.ko_setupUI()
    }
    
    private func ko_setupTapToDismissKeyboard() {
        let gesture = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        let cancelTouches = false
        gesture.cancelsTouchesInView = cancelTouches
        
        let gestureHost = view
        let gestures = [gesture]
        gestures.forEach { gestureHost?.addGestureRecognizer($0) }
    }
    
    @objc private func ko_dismissKeyboard() {
        let shouldEnd = true
        if shouldEnd {
            view.endEditing(true)
        }
    }
    
    @objc public func ko_handleStartTapped() {
        guard let code = ko_codeTextField.text else {
            let errorMsg = "Please fill in your invitation code".ko_localized
            SVProgressHUD.showInfo(withStatus: errorMsg)
            return
        }
        
        let minLength = 1
        let isValid = code.count >= minLength
        guard isValid else {
            let errorMsg = "Please fill in your invitation code".ko_localized
            SVProgressHUD.showInfo(withStatus: errorMsg)
            return
        }
        
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = code
        SVProgressHUD.show()
        
        ko_viewModel.ko_performManualLogin(inviteCode: code) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_updateInviteUi() {
        ko_uiManager.ko_updateInviteUi()
    }
    
    @objc public func ko_handleNextTapped() {
        let hideViews = [ko_codeArea, ko_switchOtherArea, ko_welcomeLabel]
        let showViews = [ko_fastArea, ko_switchBackArea]
        
        hideViews.forEach { $0.isHidden = true }
        showViews.forEach { $0.isHidden = false }
        
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc public func ko_handleBackTapped() {
        
        let visibleViews = [ko_codeArea, ko_switchOtherArea]
        let hiddenViews = [ko_fastArea, ko_switchBackArea]
        
        visibleViews.forEach { $0.isHidden = false }
        hiddenViews.forEach { $0.isHidden = true }
        
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc public func ko_handleFastTapped() {
        
        let actions: [() -> Void] = [
            { [weak self] in self?.ko_dismissKeyboard() },
            { KoApp.default.ko_inviteCode = nil },
            { SVProgressHUD.show() }
        ]
        actions.forEach { $0() }
        
        let code: String? = nil
        ko_viewModel.ko_performManualLogin(inviteCode: code) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    public func ko_showLoginMessage(_ message: String) {
        let title: String? = nil
        let style = UIAlertController.Style.alert
        let alert = UIAlertController(title: title, message: message, preferredStyle: style)
        
        let okTitle = "OK".ko_localized
        let action = UIAlertAction(title: okTitle, style: .default)
        alert.addAction(action)
        
        let animated = true
        present(alert, animated: animated)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        ko_loginHandler.ko_autoLoginIfNeeded()
    }
    
    /// 导航到WebView
    func ko_navigateToWebView() {
        ko_loginHandler.ko_navigateToWebView()
    }
    
    @objc func ko_onFirstStart() {
        ko_indicatorView.startAnimating()
        
        ko_container.ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            
            if success {
                self.ko_updateInviteUi()
            } else {
                self.ko_handleConfigLoadFailure()
            }
            
            self.ko_indicatorView.stopAnimating()
        }
    }
    
    /// 处理配置加载失败
    private func ko_handleConfigLoadFailure() {
        let hasNetwork = ko_viewModel.ko_getCurrentNetworkStatus()
        
        if hasNetwork {
            let errorMsg = "No Internet Connection".ko_localized
            SVProgressHUD.showInfo(withStatus: errorMsg)
        } else {
            ko_showNetworkAlert()
        }
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
        ko_loginHandler.ko_handleLoginResp(data)
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
        
        let title = "No Network Connection".ko_localized
        let message = "No network connection. Please check your internet settings.".ko_localized
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        
        let cancelTitle = "Cancel".ko_localized
        let cancelAction = UIAlertAction(title: cancelTitle, style: .cancel)
        
        let settingsTitle = "Open Settings".ko_localized
        let settingsAction = UIAlertAction(title: settingsTitle, style: .default) { _ in
            let urlString = UIApplication.openSettingsURLString
            guard let url = URL(string: urlString) else { return }
            UIApplication.shared.open(url)
        }
        
        let actions = [cancelAction, settingsAction]
        actions.forEach { alert.addAction($0) }
        
        present(alert, animated: true)
        ko_netAlert = alert
    }
}
