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

/// 登录UI状态配置
private class KoLoginUIStateConfig {
    var ko_contentHidden: Bool = true
    var ko_codeAreaHidden: Bool = true
    var ko_welcomeHidden: Bool = true
    var ko_fastAreaHidden: Bool = true
    var ko_switchOtherHidden: Bool = true
    var ko_switchBackHidden: Bool = true
    
    func ko_applyTo(controller: KoLoginViewController) {
        controller.ko_contentView.isHidden = ko_contentHidden
        controller.ko_codeArea.isHidden = ko_codeAreaHidden
        controller.ko_welcomeLabel.isHidden = ko_welcomeHidden
        controller.ko_fastArea.isHidden = ko_fastAreaHidden
        controller.ko_switchOtherArea.isHidden = ko_switchOtherHidden
        controller.ko_switchBackArea.isHidden = ko_switchBackHidden
    }
}

/// 键盘事件处理器
private class KoKeyboardEventHandler {
    weak var ko_targetView: UIView?
    
    init(view: UIView?) {
        self.ko_targetView = view
    }
    
    func ko_handleShow(keyboardHeight: CGFloat, duration: TimeInterval) {
        let translationY = -keyboardHeight / 2
        UIView.animate(withDuration: duration) { [weak self] in
            self?.ko_targetView?.transform = CGAffineTransform(translationX: 0, y: translationY)
        }
    }
    
    func ko_handleHide(duration: TimeInterval) {
        UIView.animate(withDuration: duration) { [weak self] in
            self?.ko_targetView?.transform = .identity
        }
    }
}

/// 通知订阅配置
private struct KoNotificationSubscription {
    let ko_name: Notification.Name
    let ko_selector: Selector
}

@objcMembers public class KoLoginViewController: UIViewController {
    private let ko_container = KoDependencyContainer.default
    private let ko_viewModel = KoLoginViewModel()
    fileprivate lazy var ko_keyboardHandler: KoKeyboardEventHandler = {
        return KoKeyboardEventHandler(view: self.view)
    }()
    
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
    
    let ko_switchOtherArea: UIButton = {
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
    
    let ko_switchBackArea: UIButton = {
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
        let subscriptions: [KoNotificationSubscription] = [
            KoNotificationSubscription(ko_name: Notification.Name(rawValue: "GetInviteCode"), ko_selector: #selector(ko_onInviteCode)),
            KoNotificationSubscription(ko_name: UIApplication.didEnterBackgroundNotification, ko_selector: #selector(ko_onBackground)),
            KoNotificationSubscription(ko_name: UIApplication.willEnterForegroundNotification, ko_selector: #selector(ko_onForeground)),
            KoNotificationSubscription(ko_name: UIResponder.keyboardWillShowNotification, ko_selector: #selector(ko_keyboardWillShow)),
            KoNotificationSubscription(ko_name: UIResponder.keyboardWillHideNotification, ko_selector: #selector(ko_keyboardWillHide))
        ]
        
        subscriptions.forEach { subscription in
            NotificationCenter.default.addObserver(self, selector: subscription.ko_selector, name: subscription.ko_name, object: nil)
        }
    }
    
    func ko_checkPasteboard() {
        let checkState = ko_evaluatePasteboardCheckState()
        guard checkState["canProceed"] as? Bool == true else { return }
        
        ko_hasCheckPasteboard = true
        ko_processPasteboardContent()
    }
    
    /// 评估剪贴板检查状态
    private func ko_evaluatePasteboardCheckState() -> [String: Any] {
        var state: [String: Any] = ["canProceed": false]
        
        let conditions: [() -> Bool] = [
            { [weak self] in self?.view.superview != nil },
            { [weak self] in !(self?.ko_codeArea.isHidden ?? true) },
            { [weak self] in !CGSizeEqualToSize(.zero, self?.ko_codeArea.bounds.size ?? .zero) },
            { [weak self] in !(self?.ko_hasCheckPasteboard ?? true) }
        ]
        
        let allConditionsMet = conditions.allSatisfy { $0() }
        state["canProceed"] = allConditionsMet
        return state
    }
    
    /// 处理剪贴板内容
    private func ko_processPasteboardContent() {
        guard UIPasteboard.general.hasStrings else { return }
        
        let pasteboardText = UIPasteboard.general.string
        let isValidInviteCode = (pasteboardText?.count == 6)
        
        if isValidInviteCode {
            ko_codeTextField.text = pasteboardText
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
            ko_scheduleAutoLoginFromPasteboard()
        } else {
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
        }
    }
    
    /// 调度从剪贴板自动登录
    private func ko_scheduleAutoLoginFromPasteboard() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self = self else { return }
            let hasNetworkConnection = self.ko_netReachable
            let isNewUser = KoDependencyContainer.default.ko_keychain.ko_read(key: "lastLoginId") == nil
            
            if hasNetworkConnection && isNewUser {
                self.ko_handleStartTapped()
            }
        }
    }
    
    @objc func ko_keyboardWillShow(_ notification: Notification) {
        let keyboardParams = ko_extractKeyboardParams(from: notification)
        guard let height = keyboardParams["height"] as? CGFloat,
              let duration = keyboardParams["duration"] as? TimeInterval else { return }
        
        ko_keyboardHandler.ko_handleShow(keyboardHeight: height, duration: duration)
    }
    
    @objc func ko_keyboardWillHide(_ notification: Notification) {
        let keyboardParams = ko_extractKeyboardParams(from: notification)
        guard let duration = keyboardParams["duration"] as? TimeInterval else { return }
        
        ko_keyboardHandler.ko_handleHide(duration: duration)
    }
    
    /// 从通知中提取键盘参数
    private func ko_extractKeyboardParams(from notification: Notification) -> [String: Any] {
        var params: [String: Any] = [:]
        guard let userInfo = notification.userInfo else { return params }
        
        if let frame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect {
            params["height"] = frame.height
        }
        if let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval {
            params["duration"] = duration
        }
        return params
    }
    
    
    @objc func ko_onInviteCode(_ n: NSNotification) {
        if let code = n.userInfo?["code"] as? String, code.count > 0 {
            ko_codeTextField.text = code
        }
    }
    
    @objc func ko_onBackground(_ n: NSNotification) {
        ko_hasCheckPasteboard = false
    }
    
    @objc func ko_onForeground(_ n: NSNotification) {
        ko_checkPasteboard()
    }
    
    private func ko_setupUI() {
        view.backgroundColor = .white
        ko_setupBackgroundLayer()
        ko_setupIndicatorLayer()
        ko_setupContentContainer()
        ko_setupCodeInputArea()
        ko_setupSwitchOtherSection()
        ko_setupSwitchBackSection()
        ko_setupWelcomeSection()
        ko_setupFastLoginSection()
        ko_bindButtonActions()
        ko_applyInitialVisibility()
    }
    
    /// 设置背景层
    private func ko_setupBackgroundLayer() {
        view.addSubview(ko_backgroundImageView)
        ko_backgroundImageView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }
    
    /// 设置加载指示器层
    private func ko_setupIndicatorLayer() {
        view.addSubview(ko_indicatorView)
        ko_indicatorView.snp.makeConstraints { make in
            make.centerX.equalToSuperview()
            make.bottom.equalTo(view.snp.bottom).offset(-80)
        }
    }
    
    /// 设置内容容器
    private func ko_setupContentContainer() {
        view.addSubview(ko_contentView)
        ko_contentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.equalTo(335)
            make.height.equalTo(183)
        }
    }
    
    /// 设置邀请码输入区域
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
        
        ko_startButton.snp.makeConstraints { make in
            make.centerY.equalToSuperview()
            make.right.equalToSuperview().offset(-10)
            make.height.equalTo(34)
            make.width.equalTo(ko_startButton.bounds.size.width)
        }
        
        ko_codeTextField.snp.makeConstraints { make in
            make.top.bottom.equalToSuperview()
            make.left.equalToSuperview().offset(16)
            make.right.equalTo(ko_startButton.snp.left).offset(-10)
        }
    }
    
    /// 设置切换其他方式区域
    private func ko_setupSwitchOtherSection() {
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
    }
    
    /// 设置返回邀请码区域
    private func ko_setupSwitchBackSection() {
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
    
    /// 设置欢迎区域
    private func ko_setupWelcomeSection() {
        ko_contentView.addSubview(ko_welcomeLabel)
        ko_welcomeLabel.snp.makeConstraints { make in
            make.top.equalTo(ko_contentView).offset(50)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_codeArea)
        }
    }
    
    /// 设置快速登录区域
    private func ko_setupFastLoginSection() {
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
    
    /// 绑定按钮事件
    private func ko_bindButtonActions() {
        let actionMappings: [(UIControl, Selector)] = [
            (ko_startButton, #selector(ko_handleStartTapped)),
            (ko_switchOtherArea, #selector(ko_handleNextTapped)),
            (ko_fastArea, #selector(ko_handleFastTapped)),
            (ko_switchBackArea, #selector(ko_handleBackTapped))
        ]
        
        actionMappings.forEach { control, selector in
            control.addTarget(self, action: selector, for: .touchUpInside)
        }
    }
    
    /// 应用初始可见性状态
    private func ko_applyInitialVisibility() {
        let initialState = KoLoginUIStateConfig()
        initialState.ko_contentHidden = true
        initialState.ko_codeAreaHidden = true
        initialState.ko_switchOtherHidden = true
        initialState.ko_welcomeHidden = true
        initialState.ko_applyTo(controller: self)
    }
    
    private func ko_setupTapToDismissKeyboard() {
        let tap = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        tap.cancelsTouchesInView = false
        view.addGestureRecognizer(tap)
    }
    
    @objc private func ko_dismissKeyboard() {
        view.endEditing(true)
    }
    
    @objc private func ko_handleStartTapped() {
        let validationResult = ko_validateInviteCodeInput()
        guard validationResult["isValid"] as? Bool == true else {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        
        let inviteCode = validationResult["code"] as? String
        ko_executeLoginWithCode(inviteCode)
    }
    
    /// 验证邀请码输入
    private func ko_validateInviteCodeInput() -> [String: Any] {
        var result: [String: Any] = ["isValid": false]
        guard let text = ko_codeTextField.text else { return result }
        guard text.count > 0 else { return result }
        result["isValid"] = true
        result["code"] = text
        return result
    }
    
    /// 使用邀请码执行登录
    private func ko_executeLoginWithCode(_ code: String?) {
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = code
        SVProgressHUD.show()
        
        ko_viewModel.ko_performManualLogin(inviteCode: code) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()
        
        let stateConfig = ko_buildUIStateForCurrentMode()
        stateConfig.ko_applyTo(controller: self)
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }
    }
    
    /// 根据当前模式构建UI状态
    private func ko_buildUIStateForCurrentMode() -> KoLoginUIStateConfig {
        let config = KoLoginUIStateConfig()
        
        // 审核模式仅对首次安装用户生效（没有进入过B面）
        let isReviewModeForNewUser = KoApp.default.ko_showInvite && !ko_showFastEntry
        
        config.ko_contentHidden = false
        
        switch isReviewModeForNewUser {
        case true:
            // 审核模式 + 首次安装用户：只展示快速登录入口 + 欢迎文案
            config.ko_codeAreaHidden = true
            config.ko_welcomeHidden = false
            config.ko_fastAreaHidden = false
            config.ko_switchOtherHidden = true
            config.ko_switchBackHidden = true
        case false:
            // 非审核模式 或 老用户：正常展示邀请码登录入口
            config.ko_codeAreaHidden = false
            config.ko_welcomeHidden = true
            config.ko_fastAreaHidden = true
            config.ko_switchBackHidden = true
            // "切换其他方式" 按钮：配置强制显示 或 有历史登录记录时显示
            let shouldShowOther = (KoApp.default.ko_forceShowOtherMethod == true) || ko_showFastEntry
            config.ko_switchOtherHidden = !shouldShowOther
        }
        
        return config
    }
    
    @objc private func ko_handleNextTapped() {
        let transitionConfig = KoLoginUIStateConfig()
        transitionConfig.ko_contentHidden = false
        transitionConfig.ko_codeAreaHidden = true
        transitionConfig.ko_switchOtherHidden = true
        transitionConfig.ko_welcomeHidden = true
        transitionConfig.ko_fastAreaHidden = false
        transitionConfig.ko_switchBackHidden = false
        transitionConfig.ko_applyTo(controller: self)
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleBackTapped() {
        let transitionConfig = KoLoginUIStateConfig()
        transitionConfig.ko_contentHidden = false
        transitionConfig.ko_codeAreaHidden = false
        transitionConfig.ko_switchOtherHidden = false
        transitionConfig.ko_fastAreaHidden = true
        transitionConfig.ko_switchBackHidden = true
        transitionConfig.ko_applyTo(controller: self)
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleFastTapped() {
        ko_executeLoginWithCode(nil)
    }
    
    private func ko_showLoginMessage(_ message: String) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        present(alert, animated: true)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        ko_indicatorView.startAnimating()
        
        let isToCMode = UserDefaults.standard.bool(forKey: "toC")
        ko_applyHiddenStateForAutoLogin()
        
        let loginBranches: [String: () -> Void] = [
            "toC": { [weak self] in self?.ko_handleToCModeTransition() },
            "normal": { [weak self] in self?.ko_performNormalAutoLogin() }
        ]
        
        let branchKey = isToCMode ? "toC" : "normal"
        loginBranches[branchKey]?()
    }
    
    /// 应用自动登录时的隐藏状态
    private func ko_applyHiddenStateForAutoLogin() {
        let hiddenConfig = KoLoginUIStateConfig()
        hiddenConfig.ko_contentHidden = true
        hiddenConfig.ko_codeAreaHidden = true
        hiddenConfig.ko_switchOtherHidden = true
        hiddenConfig.ko_applyTo(controller: self)
    }
    
    /// 处理ToC模式转换
    private func ko_handleToCModeTransition() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
            let webVC = KoWebViewController()
            let navController = KoBaseNavigationController(rootViewController: webVC)
            appDelegate.window?.rootViewController = navController
            appDelegate.window?.makeKeyAndVisible()
        }
    }
    
    /// 执行正常自动登录
    private func ko_performNormalAutoLogin() {
        ko_viewModel.ko_performAutoLogin { [weak self] data in
            guard let self = self else { return }
            self.ko_indicatorView.stopAnimating()
            
            let loginSuccess = (data["result"] as? Bool) ?? false
            if !loginSuccess {
                KoDependencyContainer.default.ko_userRepository.ko_clearUser()
                self.ko_onFirstStart()
            }
            
            var mutableData = data
            mutableData["autoLogin"] = true
            self.ko_handleLoginResp(mutableData)
        }
    }
    
    @objc func ko_onFirstStart() {
        ko_indicatorView.startAnimating()
        
        ko_container.ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            self.ko_processConfigResult(success: success)
            self.ko_indicatorView.stopAnimating()
        }
    }
    
    /// 处理配置结果
    private func ko_processConfigResult(success: Bool) {
        let resultHandlers: [String: () -> Void] = [
            "success": { [weak self] in self?.ko_updateInviteUi() },
            "networkFailure": { [weak self] in self?.ko_showNetworkAlert() },
            "otherFailure": { SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized) }
        ]
        
        var handlerKey = "success"
        if !success {
            handlerKey = ko_netReachable ? "otherFailure" : "networkFailure"
        }
        
        resultHandlers[handlerKey]?()
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
        let isSuccess = (data["result"] as? Bool) ?? false
        
        switch isSuccess {
        case true:
            ko_processSuccessfulLogin(data: data)
        case false:
            ko_processFailedLogin(data: data)
        }
    }
    
    /// 处理登录成功
    private func ko_processSuccessfulLogin(data: [String: Any]) {
        SVProgressHUD.dismiss()
        
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        
        let isReviewPkg = (KoApp.default.ko_strategy?["isReviewPkg"] as? Bool) ?? false
        
        if isReviewPkg {
            appDelegate.changeRootViewController()
        } else {
            UserDefaults.standard.removeObject(forKey: "toC")
            let webVC = KoWebViewController()
            let navController = KoBaseNavigationController(rootViewController: webVC)
            appDelegate.window?.rootViewController = navController
            appDelegate.window?.makeKeyAndVisible()
            KoDependencyContainer.default.ko_keychain.ko_save(value: KoApp.default.ko_userId, key: "lastLoginId")
        }
        
        ko_bindInviteCodeIfNeeded()
    }
    
    /// 如果需要则绑定邀请码
    private func ko_bindInviteCodeIfNeeded() {
        guard let code = KoApp.default.ko_inviteCode else { return }
        guard code.count > 0 else { return }
        ko_container.ko_authService.ko_bindInviteCode(parameters: ["code": code]) { _ in }
    }
    
    /// 处理登录失败
    private func ko_processFailedLogin(data: [String: Any]) {
        KoApp.default.ko_inviteCode = nil
        
        let isAutoLogin = (data["autoLogin"] as? Bool) ?? false
        if isAutoLogin {
            SVProgressHUD.dismiss()
            ko_checkPasteboard()
            return
        }
        
        ko_handleLoginError(data: data)
    }
    
    /// 处理登录错误
    private func ko_handleLoginError(data: [String: Any]) {
        guard ko_netReachable else {
            SVProgressHUD.dismiss()
            ko_showNetworkAlert()
            return
        }
        
        let errorMessage = (data["msg"] as? String) ?? ""
        guard errorMessage.count > 0 else {
            SVProgressHUD.dismiss()
            SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
            return
        }
        
        ko_viewModel.ko_googleTranslate(errorMessage) { [weak self] translatedMessage in
            SVProgressHUD.dismiss()
            let displayMessage: String
            if let translated = translatedMessage, translated.count > 0 {
                displayMessage = translated
            } else {
                displayMessage = errorMessage
            }
            self?.ko_showLoginMessage(displayMessage)
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
        
        let alert = ko_buildNetworkAlertController()
        present(alert, animated: true)
        ko_netAlert = alert
    }
    
    /// 构建网络警告控制器
    private func ko_buildNetworkAlertController() -> UIAlertController {
        let alertTitle = "No Network Connection".ko_localized
        let alertMessage = "No network connection. Please check your internet settings.".ko_localized
        let alert = UIAlertController(title: alertTitle, message: alertMessage, preferredStyle: .alert)
        
        let cancelAction = UIAlertAction(title: "Cancel".ko_localized, style: .cancel)
        alert.addAction(cancelAction)
        
        let settingsAction = UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            guard let settingsURL = URL(string: UIApplication.openSettingsURLString) else { return }
            UIApplication.shared.open(settingsURL)
        }
        alert.addAction(settingsAction)
        
        return alert
    }
    
    /// 检查网络可用性
    fileprivate func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            
            DispatchQueue.main.async {
                let networkStatus = self.ko_processNetworkPath(path)
                completion(networkStatus)
            }
        }
        
        let monitorQueue = DispatchQueue(label: "")
        ko_monitor.start(queue: monitorQueue)
    }
    
    /// 处理网络路径状态
    private func ko_processNetworkPath(_ path: NWPath) -> Bool {
        let isConnected = (path.status == .satisfied)
        
        if isConnected {
            ko_onceHasNetwork = true
            ko_netReachable = true
            ko_netAlert?.dismiss(animated: true)
            ko_netAlert = nil
            return true
        } else {
            ko_netReachable = false
            return false
        }
    }
}
