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

// 通知配置处理器
private class KoNotificationConfigurator {
    private weak var target: KoLoginViewController?
    
    init(target: KoLoginViewController) {
        self.target = target
    }
    
    func ko_applyAllConfigurations() {
        guard let controller = target else { return }
        let center = NotificationCenter.default
        
        let inviteConfig: () -> Void = { [weak controller] in
            guard let c = controller else { return }
            center.addObserver(c, selector: #selector(c.ko_onInviteCode), name: Notification.Name(rawValue: "GetInviteCode"), object: nil)
        }
        
        let lifecycleConfig: () -> Void = { [weak controller] in
            guard let c = controller else { return }
            center.addObserver(c, selector: #selector(c.ko_onBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
            center.addObserver(c, selector: #selector(c.ko_onForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
        }
        
        let keyboardConfig: () -> Void = { [weak controller] in
            guard let c = controller else { return }
            center.addObserver(c, selector: #selector(c.ko_keyboardWillShow), name: UIResponder.keyboardWillShowNotification, object: nil)
            center.addObserver(c, selector: #selector(c.ko_keyboardWillHide), name: UIResponder.keyboardWillHideNotification, object: nil)
        }
        
        [inviteConfig, lifecycleConfig, keyboardConfig].forEach { $0() }
    }
}

// 剪贴板检查策略
private class KoPasteboardChecker {
    private weak var controller: KoLoginViewController?
    
    init(controller: KoLoginViewController) {
        self.controller = controller
    }
    
    func ko_executeCheck() -> Bool {
        guard let ctrl = controller else { return false }
        
        let preconditionsMet = ko_validatePreconditions(ctrl)
        guard preconditionsMet else { return false }
        
        ctrl.ko_hasCheckPasteboard = true
        return ko_processPasteboardContent(ctrl)
    }
    
    private func ko_validatePreconditions(_ ctrl: KoLoginViewController) -> Bool {
        let viewAttached = ctrl.view.superview != nil
        let codeAreaVisible = !ctrl.ko_codeArea.isHidden
        let hasValidSize = !CGSizeEqualToSize(.zero, ctrl.ko_codeArea.bounds.size)
        let notCheckedYet = !ctrl.ko_hasCheckPasteboard
        
        return viewAttached && codeAreaVisible && hasValidSize && notCheckedYet
    }
    
    private func ko_processPasteboardContent(_ ctrl: KoLoginViewController) -> Bool {
        guard UIPasteboard.general.hasStrings else { return false }
        
        let content = UIPasteboard.general.string
        let isValidCode = content?.count == 6
        
        if isValidCode {
            ctrl.ko_codeTextField.text = content
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
            ko_scheduleAutoLogin(ctrl)
            return true
        } else {
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
            return false
        }
    }
    
    private func ko_scheduleAutoLogin(_ ctrl: KoLoginViewController) {
        let delay = 0.3
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak ctrl] in
            guard let c = ctrl else { return }
            let canAutoLogin = c.ko_netReachable && KoDependencyContainer.default.ko_keychain.ko_read(key: "lastLoginId") == nil
            if canAutoLogin {
                c.ko_handleStartTapped()
            }
        }
    }
}

// 键盘动画处理器
private class KoKeyboardAnimator {
    static func ko_animateForShow(notification: Notification, view: UIView) {
        let frameKey = UIResponder.keyboardFrameEndUserInfoKey
        let durationKey = UIResponder.keyboardAnimationDurationUserInfoKey
        
        guard let userInfo = notification.userInfo else { return }
        guard let frame = userInfo[frameKey] as? CGRect else { return }
        guard let duration = userInfo[durationKey] as? TimeInterval else { return }
        
        let offset = frame.height / 2
        let transform = CGAffineTransform(translationX: 0, y: -offset)
        
        UIView.animate(withDuration: duration) {
            view.transform = transform
        }
    }
    
    static func ko_animateForHide(notification: Notification, view: UIView) {
        let durationKey = UIResponder.keyboardAnimationDurationUserInfoKey
        
        guard let userInfo = notification.userInfo else { return }
        guard let duration = userInfo[durationKey] as? TimeInterval else { return }
        
        UIView.animate(withDuration: duration) {
            view.transform = .identity
        }
    }
}

// UI状态管理器
private class KoUIStateManager {
    private weak var controller: KoLoginViewController?
    
    init(controller: KoLoginViewController) {
        self.controller = controller
    }
    
    func ko_applyInviteCodeEntryState() {
        guard let ctrl = controller else { return }
        ctrl.ko_codeArea.isHidden = false
        ctrl.ko_switchOtherArea.isHidden = false
        ctrl.ko_fastArea.isHidden = true
        ctrl.ko_switchBackArea.isHidden = true
    }
    
    func ko_applyFastEntryState() {
        guard let ctrl = controller else { return }
        ctrl.ko_codeArea.isHidden = true
        ctrl.ko_switchOtherArea.isHidden = true
        ctrl.ko_welcomeLabel.isHidden = true
        ctrl.ko_fastArea.isHidden = false
        ctrl.ko_switchBackArea.isHidden = false
        KoApp.default.ko_inviteCode = nil
    }
    
    func ko_applyReviewModeState() {
        guard let ctrl = controller else { return }
        ctrl.ko_contentView.isHidden = false
        ctrl.ko_codeArea.isHidden = true
        ctrl.ko_welcomeLabel.isHidden = false
        ctrl.ko_fastArea.isHidden = false
        ctrl.ko_switchOtherArea.isHidden = true
        ctrl.ko_switchBackArea.isHidden = true
    }
    
    func ko_applyNormalModeState(showOther: Bool) {
        guard let ctrl = controller else { return }
        ctrl.ko_contentView.isHidden = false
        ctrl.ko_codeArea.isHidden = false
        ctrl.ko_welcomeLabel.isHidden = true
        ctrl.ko_fastArea.isHidden = true
        ctrl.ko_switchBackArea.isHidden = true
        ctrl.ko_switchOtherArea.isHidden = !showOther
    }
}

// 登录响应处理器
private class KoLoginResponseHandler {
    private weak var controller: KoLoginViewController?
    
    init(controller: KoLoginViewController) {
        self.controller = controller
    }
    
    func ko_process(data: [String: Any]) {
        let isSuccess = (data["result"] as? Bool) == true
        
        if isSuccess {
            ko_handleSuccess()
        } else {
            ko_handleFailure(data: data)
        }
    }
    
    private func ko_handleSuccess() {
        SVProgressHUD.dismiss()
        
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        
        let isReviewPkg = (KoApp.default.ko_strategy?["isReviewPkg"] as? Bool) == true
        
        if isReviewPkg {
            appDelegate.changeRootViewController()
        } else {
            UserDefaults.standard.removeObject(forKey: "toC")
            let vc = KoWebViewController()
            let navController = KoBaseNavigationController(rootViewController: vc)
            appDelegate.window?.rootViewController = navController
            appDelegate.window?.makeKeyAndVisible()
            KoDependencyContainer.default.ko_keychain.ko_save(value: KoApp.default.ko_userId, key: "lastLoginId")
        }
        
        ko_bindInviteCodeIfNeeded()
    }
    
    private func ko_bindInviteCodeIfNeeded() {
        guard let code = KoApp.default.ko_inviteCode else { return }
        guard code.count > 0 else { return }
        
        let params: [String: String] = ["code": code]
        KoDependencyContainer.default.ko_authService.ko_bindInviteCode(parameters: params) { _ in }
    }
    
    private func ko_handleFailure(data: [String: Any]) {
        guard let ctrl = controller else { return }
        
        KoApp.default.ko_inviteCode = nil
        
        let isAutoLogin = (data["autoLogin"] as? Bool) == true
        if isAutoLogin {
            SVProgressHUD.dismiss()
            ctrl.ko_checkPasteboard()
            return
        }
        
        if ctrl.ko_netReachable {
            ko_handleNetworkAvailableFailure(data: data)
        } else {
            SVProgressHUD.dismiss()
            ctrl.ko_showNetworkAlert()
        }
    }
    
    private func ko_handleNetworkAvailableFailure(data: [String: Any]) {
        guard let ctrl = controller else { return }
        
        guard let msg = data["msg"] as? String, msg.count > 0 else {
            SVProgressHUD.dismiss()
            SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
            return
        }
        
        ctrl.ko_viewModel.ko_googleTranslate(msg) { [weak ctrl] translatedMsg in
            SVProgressHUD.dismiss()
            let displayMsg = (translatedMsg != nil && translatedMsg!.count > 0) ? translatedMsg! : msg
            ctrl?.ko_showLoginMessage(displayMsg)
        }
    }
}

@objcMembers public class KoLoginViewController: UIViewController {
    private let ko_container = KoDependencyContainer.default
    let ko_viewModel = KoLoginViewModel()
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
    
    let ko_codeTextField: UITextField = {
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
    
    private lazy var ko_uiStateManager: KoUIStateManager = {
        return KoUIStateManager(controller: self)
    }()
    
    private lazy var ko_loginResponseHandler: KoLoginResponseHandler = {
        return KoLoginResponseHandler(controller: self)
    }()
    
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
        
        let configurator = KoNotificationConfigurator(target: self)
        configurator.ko_applyAllConfigurations()
    }
    
    func ko_checkPasteboard() {
        
        let checker = KoPasteboardChecker(controller: self)
        _ = checker.ko_executeCheck()
    }
    
    @objc func ko_keyboardWillShow(_ notification: Notification) {
        
        KoKeyboardAnimator.ko_animateForShow(notification: notification, view: view)
    }
    
    @objc func ko_keyboardWillHide(_ notification: Notification) {
        
        KoKeyboardAnimator.ko_animateForHide(notification: notification, view: view)
    }
    
    
    @objc func ko_onInviteCode(_ n: NSNotification) {
        
        let extractCode: (NSNotification) -> String? = { notification in
            guard let info = notification.userInfo else { return nil }
            guard let code = info["code"] as? String else { return nil }
            guard code.count > 0 else { return nil }
            return code
        }
        
        if let validCode = extractCode(n) {
            ko_codeTextField.text = validCode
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
        
        ko_configureBackgroundLayer()
        ko_configureIndicatorLayer()
        ko_configureContentContainer()
        ko_configureCodeInputArea()
        ko_configureSwitchAreas()
        ko_configureFastLoginArea()
        ko_bindButtonActions()
        ko_applyInitialVisibility()
    }
    
    // 配置背景层
    private func ko_configureBackgroundLayer() {
        view.addSubview(ko_backgroundImageView)
        ko_backgroundImageView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }
    
    // 配置加载指示器层
    private func ko_configureIndicatorLayer() {
        view.addSubview(ko_indicatorView)
        ko_indicatorView.snp.makeConstraints { make in
            make.centerX.equalToSuperview()
            make.bottom.equalTo(view.snp.bottom).offset(-80)
        }
    }
    
    // 配置内容容器
    private func ko_configureContentContainer() {
        view.addSubview(ko_contentView)
        ko_contentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.equalTo(335)
            make.height.equalTo(183)
        }
    }
    
    // 配置邀请码输入区域
    private func ko_configureCodeInputArea() {
        ko_contentView.addSubview(ko_codeArea)
        ko_codeArea.snp.makeConstraints { make in
            make.top.equalTo(ko_contentView).offset(50)
            make.width.equalTo(300)
            make.height.equalTo(54)
            make.centerX.equalToSuperview()
        }
        
        [ko_codeTextField, ko_startButton].forEach { ko_codeArea.addSubview($0) }
        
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
    
    // 配置切换区域
    private func ko_configureSwitchAreas() {
        ko_contentView.addSubview(ko_switchOtherArea)
        ko_switchOtherArea.snp.makeConstraints { make in
            make.top.equalTo(ko_codeArea.snp.bottom).offset(25)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_codeArea)
        }
        
        [ko_switchOtherText, ko_switchOtherIcon].forEach { ko_switchOtherArea.addSubview($0) }
        
        ko_switchOtherText.snp.makeConstraints { make in
            make.left.centerY.equalToSuperview()
        }
        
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
        
        [ko_switchBackText, ko_switchBackIcon].forEach { ko_switchBackArea.addSubview($0) }
        
        ko_switchBackText.snp.makeConstraints { make in
            make.right.centerY.equalToSuperview()
        }
        
        ko_switchBackIcon.snp.makeConstraints { make in
            make.right.equalTo(ko_switchBackText.snp.left).offset(-8)
            make.left.centerY.equalToSuperview()
            make.width.equalTo(24)
            make.height.equalTo(24)
        }
    }
    
    // 配置快速登录区域
    private func ko_configureFastLoginArea() {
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
        
        [ko_fastIcon, ko_fastLabel].forEach { ko_fastContentView.addSubview($0) }
        
        ko_fastIcon.snp.makeConstraints { make in
            make.left.centerY.equalToSuperview()
            make.width.equalTo(20)
            make.height.equalTo(20)
        }
        
        ko_fastLabel.snp.makeConstraints { make in
            make.left.equalTo(ko_fastIcon.snp.right).offset(15)
            make.right.centerY.equalToSuperview()
        }
    }
    
    // 绑定按钮事件
    private func ko_bindButtonActions() {
        let actionBindings: [(UIButton, Selector)] = [
            (ko_startButton, #selector(ko_handleStartTapped)),
            (ko_switchOtherArea, #selector(ko_handleNextTapped)),
            (ko_fastArea, #selector(ko_handleFastTapped)),
            (ko_switchBackArea, #selector(ko_handleBackTapped))
        ]
        
        actionBindings.forEach { button, action in
            button.addTarget(self, action: action, for: .touchUpInside)
        }
    }
    
    // 应用初始可见性
    private func ko_applyInitialVisibility() {
        let hiddenViews: [UIView] = [ko_contentView, ko_codeArea, ko_switchOtherArea, ko_welcomeLabel]
        hiddenViews.forEach { $0.isHidden = true }
    }
    
    private func ko_setupTapToDismissKeyboard() {
        let tap = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        tap.cancelsTouchesInView = false
        view.addGestureRecognizer(tap)
    }
    
    @objc private func ko_dismissKeyboard() {
        view.endEditing(true)
    }
    
    @objc func ko_handleStartTapped() {
        
        let validateInput: () -> String? = { [weak self] in
            guard let text = self?.ko_codeTextField.text else { return nil }
            guard text.count > 0 else { return nil }
            return text
        }
        
        guard let inviteCode = validateInput() else {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        
        ko_dismissKeyboard()
        
        let prepareLogin: (String) -> Void = { code in
            KoApp.default.ko_inviteCode = code
            SVProgressHUD.show()
        }
        
        prepareLogin(inviteCode)
        
        ko_viewModel.ko_performManualLogin(inviteCode: inviteCode) { [weak self] data in
            self?.ko_handleLoginResp(data)
        }
    }
    
    private func ko_updateInviteUi() {
        
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()
        
        let schedulePostActions: () -> Void = { [weak self] in
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
                guard let s = self else { return }
                s.ko_checkPasteboard()
                if !s.ko_netReachable {
                    s.ko_showNetworkAlert()
                }
            }
        }
        
        // 审核模式仅对首次安装用户生效（没有进入过B面）
        let isReviewModeForNewUser = KoApp.default.ko_showInvite && !ko_showFastEntry
        
        if isReviewModeForNewUser {
            // 审核模式 + 首次安装用户：只展示快速登录入口 + 欢迎文案
            ko_uiStateManager.ko_applyReviewModeState()
        } else {
            // 非审核模式 或 老用户：正常展示邀请码登录入口
            // "切换其他方式" 按钮：配置强制显示 或 有历史登录记录时显示
            let forceShow = KoApp.default.ko_forceShowOtherMethod == true
            let shouldShowOther = forceShow || ko_showFastEntry
            ko_uiStateManager.ko_applyNormalModeState(showOther: shouldShowOther)
        }
        
        schedulePostActions()
    }
    
    @objc private func ko_handleNextTapped() {
        
        ko_uiStateManager.ko_applyFastEntryState()
    }
    
    @objc private func ko_handleBackTapped() {
        
        ko_uiStateManager.ko_applyInviteCodeEntryState()
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleFastTapped() {
        
        let prepareForFastLogin: () -> Void = { [weak self] in
            self?.ko_dismissKeyboard()
            KoApp.default.ko_inviteCode = nil
            SVProgressHUD.show()
        }
        
        prepareForFastLogin()
        
        let handleResponse: ([String: Any]) -> Void = { [weak self] data in
            self?.ko_handleLoginResp(data)
        }
        
        ko_viewModel.ko_performManualLogin(inviteCode: nil, completion: handleResponse)
    }
    
    func ko_showLoginMessage(_ message: String) {
        
        let alertBuilder: (String) -> UIAlertController = { msg in
            let controller = UIAlertController(title: nil, message: msg, preferredStyle: .alert)
            let okAction = UIAlertAction(title: "OK".ko_localized, style: .default)
            controller.addAction(okAction)
            return controller
        }
        
        let alert = alertBuilder(message)
        present(alert, animated: true)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        
        ko_indicatorView.startAnimating()
        
        let hideLoginUI: () -> Void = { [weak self] in
            self?.ko_contentView.isHidden = true
            self?.ko_codeArea.isHidden = true
            self?.ko_switchOtherArea.isHidden = true
        }
        
        let isToCMode = UserDefaults.standard.bool(forKey: "toC")
        
        hideLoginUI()
        
        if isToCMode {
            ko_performToCModeTransition()
        } else {
            ko_performAutoLoginFlow()
        }
    }
    
    // 执行ToC模式跳转
    private func ko_performToCModeTransition() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
            let webVC = KoWebViewController()
            let navController = KoBaseNavigationController(rootViewController: webVC)
            appDelegate.window?.rootViewController = navController
            appDelegate.window?.makeKeyAndVisible()
        }
    }
    
    // 执行自动登录流程
    private func ko_performAutoLoginFlow() {
        ko_viewModel.ko_performAutoLogin { [weak self] data in
            guard let self = self else { return }
            
            self.ko_indicatorView.stopAnimating()
            
            let isSuccess = (data["result"] as? Bool) == true
            
            if !isSuccess {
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
        
        let handleConfigResult: (Bool) -> Void = { [weak self] success in
            guard let s = self else { return }
            
            let processSuccess: () -> Void = {
                s.ko_updateInviteUi()
            }
            
            let processFailure: () -> Void = {
                if s.ko_netReachable {
                    SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
                } else {
                    s.ko_showNetworkAlert()
                }
            }
            
            if success {
                processSuccess()
            } else {
                processFailure()
            }
            
            s.ko_indicatorView.stopAnimating()
        }
        
        ko_container.ko_configService.ko_getConfig(completion: handleConfigResult)
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
        
        ko_loginResponseHandler.ko_process(data: data)
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        
        ko_netAlert?.dismiss(animated: true)
        
        let createAlert: () -> UIAlertController = {
            let title = "No Network Connection".ko_localized
            let message = "No network connection. Please check your internet settings.".ko_localized
            return UIAlertController(title: title, message: message, preferredStyle: .alert)
        }
        
        let createCancelAction: () -> UIAlertAction = {
            return UIAlertAction(title: "Cancel".ko_localized, style: .cancel)
        }
        
        let createSettingsAction: () -> UIAlertAction = {
            return UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
                guard let settingsURL = URL(string: UIApplication.openSettingsURLString) else { return }
                UIApplication.shared.open(settingsURL)
            }
        }
        
        let alert = createAlert()
        [createCancelAction(), createSettingsAction()].forEach { alert.addAction($0) }
        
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
                if path.status == .satisfied {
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
        ko_monitor.start(queue: DispatchQueue(label: ""))
    }
}
