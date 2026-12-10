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
    private var ko_uiAssembler: KoLoginUIAssembler?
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
        let bindings: [(Notification.Name, Selector)] = [
            (Notification.Name(rawValue: "GetInviteCode"), #selector(ko_onInviteCode)),
            (UIApplication.didEnterBackgroundNotification, #selector(ko_onBackground)),
            (UIApplication.willEnterForegroundNotification, #selector(ko_onForeground)),
            (UIResponder.keyboardWillShowNotification, #selector(ko_keyboardWillShow)),
            (UIResponder.keyboardWillHideNotification, #selector(ko_keyboardWillHide))
        ]
        bindings.forEach { pair in
            center.addObserver(self, selector: pair.1, name: pair.0, object: nil)
        }
    }
    
    func ko_checkPasteboard() {
        let preconditionsFailed = (self.view.superview == nil)
            || ko_codeArea.isHidden
            || CGSizeEqualToSize(.zero, ko_codeArea.bounds.size)
            || ko_hasCheckPasteboard
        guard !preconditionsFailed else { return }
        ko_hasCheckPasteboard = true

        guard UIPasteboard.general.hasStrings else { return }
        let clipText = UIPasteboard.general.string
        let isValidCode = (clipText?.count == 6)

        guard isValidCode else {
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
            return
        }

        ko_codeTextField.text = clipText
        SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self = self else { return }
            self.ko_triggerAutoStartIfEligible()
        }
    }

    /// 剪贴板填充后判断是否自动触发登录
    private func ko_triggerAutoStartIfEligible() {
        let hasNetwork = ko_netReachable
        let isFirstUser = (KoDependencyContainer.default.ko_keychain.ko_read(key: "lastLoginId") == nil)
        guard hasNetwork, isFirstUser else { return }
        ko_handleStartTapped()
    }
    
    @objc func ko_keyboardWillShow(_ notification: Notification) {
        let extracted = ko_extractKeyboardMetrics(notification)
        guard let height = extracted["height"] as? CGFloat,
              let dur = extracted["duration"] as? TimeInterval else { return }
        UIView.animate(withDuration: dur) {
            self.view.transform = CGAffineTransform(translationX: 0, y: -height / 2)
        }
    }
    
    @objc func ko_keyboardWillHide(_ notification: Notification) {
        let extracted = ko_extractKeyboardMetrics(notification)
        guard let dur = extracted["duration"] as? TimeInterval else { return }
        UIView.animate(withDuration: dur) {
            self.view.transform = .identity
        }
    }

    /// 从键盘通知中提取高度和动画时长
    private func ko_extractKeyboardMetrics(_ notification: Notification) -> [String: Any] {
        var info: [String: Any] = [:]
        guard let userInfo = notification.userInfo else { return info }
        if let frame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect {
            info["height"] = frame.height
        }
        if let dur = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval {
            info["duration"] = dur
        }
        return info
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
        let assembler = KoLoginUIAssembler(host: view)
        ko_uiAssembler = assembler

        assembler.ko_pinFullscreen(ko_backgroundImageView)

        assembler.ko_pinBottomCenter(ko_indicatorView, offset: -80)

        assembler.ko_pinCenter(ko_contentView, size: CGSize(width: 335, height: 183))

        ko_contentView.addSubview(ko_codeArea)
        ko_codeArea.snp.makeConstraints { make in
            make.top.equalTo(ko_contentView).offset(50)
            make.width.equalTo(300)
            make.height.equalTo(54)
            make.centerX.equalToSuperview()
        }

        ko_codeArea.addSubview(ko_codeTextField)
        ko_codeArea.addSubview(ko_startButton)
        ko_startButton.sizeToFit()
        ko_codeTextField.snp.makeConstraints { make in
            make.top.bottom.equalToSuperview()
            make.left.equalToSuperview().offset(16)
            make.right.equalTo(ko_startButton.snp.left).offset(-10)
        }
        ko_startButton.snp.makeConstraints { make in
            make.centerY.equalToSuperview()
            make.right.equalToSuperview().offset(-10)
            make.height.equalTo(34)
            make.width.equalTo(ko_startButton.frame.width)
        }

        ko_setupSwitchOtherConstraints()
        ko_setupSwitchBackConstraints()

        ko_contentView.addSubview(ko_welcomeLabel)
        ko_welcomeLabel.snp.makeConstraints { make in
            make.top.equalTo(ko_contentView).offset(50)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_codeArea)
        }

        ko_setupFastAreaConstraints()
        ko_bindButtonActions()

        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        ko_welcomeLabel.isHidden = true
    }

    /// 配置"选择其他"区域的约束
    private func ko_setupSwitchOtherConstraints() {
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

    /// 配置"返回邀请码"区域的约束
    private func ko_setupSwitchBackConstraints() {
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

    /// 配置快速登录区域的约束
    private func ko_setupFastAreaConstraints() {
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

    /// 绑定所有按钮的点击事件
    private func ko_bindButtonActions() {
        let actionMap: [(UIButton, Selector)] = [
            (ko_startButton, #selector(ko_handleStartTapped)),
            (ko_switchOtherArea, #selector(ko_handleNextTapped)),
            (ko_fastArea, #selector(ko_handleFastTapped)),
            (ko_switchBackArea, #selector(ko_handleBackTapped))
        ]
        actionMap.forEach { btn, sel in
            btn.addTarget(self, action: sel, for: .touchUpInside)
        }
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
        let validatedCode = ko_validateInviteInput()
        guard let code = validatedCode else { return }
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = code
        SVProgressHUD.show()
        ko_executeManualLogin(code)
    }

    /// 校验邀请码输入框
    private func ko_validateInviteInput() -> String? {
        guard let text = ko_codeTextField.text, text.count > 0 else {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return nil
        }
        return text
    }

    /// 执行手动登录并处理响应
    private func ko_executeManualLogin(_ code: String?) {
        ko_viewModel.ko_performManualLogin(inviteCode: code) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            guard self.ko_netReachable else {
                self.ko_showNetworkAlert()
                return
            }
        }

        // 审核模式仅对首次安装用户生效（没有进入过B面）
        let isReviewModeForNewUser = KoApp.default.ko_showInvite && !ko_showFastEntry

        let visibilityMap = ko_computeVisibilityState(isReviewModeForNewUser)
        ko_applyVisibilityState(visibilityMap)
    }

    /// 根据审核模式计算各UI元素的可见性
    private func ko_computeVisibilityState(_ reviewMode: Bool) -> [String: Bool] {
        var state: [String: Bool] = [:]
        if reviewMode {
            // 审核模式 + 首次安装用户：只展示快速登录入口 + 欢迎文案
            state["content"] = false
            state["code"] = true
            state["welcome"] = false
            state["fast"] = false
            state["switchOther"] = true
            state["switchBack"] = true
        } else {
            // 非审核模式 或 老用户：正常展示邀请码登录入口
            state["content"] = false
            state["code"] = false
            state["welcome"] = true
            state["fast"] = true
            state["switchBack"] = true
            // "切换其他方式" 按钮：配置强制显示 或 有历史登录记录时显示
            let shouldShowOther = (KoApp.default.ko_forceShowOtherMethod == true) || ko_showFastEntry
            state["switchOther"] = !shouldShowOther
        }
        return state
    }

    /// 将可见性状态应用到UI元素
    private func ko_applyVisibilityState(_ state: [String: Bool]) {
        ko_contentView.isHidden = state["content"] ?? true
        ko_codeArea.isHidden = state["code"] ?? true
        ko_welcomeLabel.isHidden = state["welcome"] ?? true
        ko_fastArea.isHidden = state["fast"] ?? true
        ko_switchOtherArea.isHidden = state["switchOther"] ?? true
        ko_switchBackArea.isHidden = state["switchBack"] ?? true
    }
    
    @objc private func ko_handleNextTapped() {
        let nextState: [String: Bool] = [
            "code": true, "switchOther": true, "welcome": true,
            "fast": false, "switchBack": false, "content": false
        ]
        ko_applyVisibilityState(nextState)
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleBackTapped() {
        let backState: [String: Bool] = [
            "code": false, "switchOther": false,
            "fast": true, "switchBack": true, "content": false
        ]
        ko_applyVisibilityState(backState)
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleFastTapped() {
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = nil
        SVProgressHUD.show()
        ko_executeManualLogin(nil)
    }
    
    private func ko_showLoginMessage(_ message: String) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        present(alert, animated: true)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        ko_indicatorView.startAnimating()
        ko_hideLoginPanels()

        let isToCMode = UserDefaults.standard.bool(forKey: "toC")
        guard !isToCMode else {
            ko_launchToCWebView()
            return
        }

        ko_viewModel.ko_performAutoLogin { [weak self] data in
            guard let self = self else { return }
            self.ko_indicatorView.stopAnimating()
            let succeeded = (data["result"] as? Bool) ?? false
            if !succeeded {
                KoDependencyContainer.default.ko_userRepository.ko_clearUser()
                self.ko_onFirstStart()
            }
            var mData = data
            mData["autoLogin"] = true
            self.ko_handleLoginResp(mData)
        }
    }

    /// 隐藏所有登录面板
    private func ko_hideLoginPanels() {
        [ko_contentView, ko_codeArea, ko_switchOtherArea].forEach { $0.isHidden = true }
    }

    /// toC模式直接跳转WebView
    private func ko_launchToCWebView() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: KoWebViewController())
            appDelegate.window?.makeKeyAndVisible()
        }
    }
    
    @objc func ko_onFirstStart() {
        ko_indicatorView.startAnimating()
        ko_container.ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            self.ko_indicatorView.stopAnimating()
            guard success else {
                self.ko_presentConnectivityFeedback()
                return
            }
            self.ko_updateInviteUi()
        }
    }

    /// 根据网络状态展示连接反馈
    private func ko_presentConnectivityFeedback() {
        guard ko_netReachable else {
            ko_showNetworkAlert()
            return
        }
        SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
        let isSuccess = (data["result"] as? Bool) ?? false
        guard isSuccess else {
            ko_handleLoginFailure(data)
            return
        }
        ko_handleLoginSuccess()
    }

    /// 处理登录成功后的导航和绑定
    private func ko_handleLoginSuccess() {
        SVProgressHUD.dismiss()
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }

        let isReview = (KoApp.default.ko_strategy?["isReviewPkg"] as? Bool) ?? false
        if isReview {
            appDelegate.changeRootViewController()
        } else {
            UserDefaults.standard.removeObject(forKey: "toC")
            let vc = KoWebViewController()
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: vc)
            appDelegate.window?.makeKeyAndVisible()
            KoDependencyContainer.default.ko_keychain.ko_save(value: KoApp.default.ko_userId, key: "lastLoginId")
        }

        if let code = KoApp.default.ko_inviteCode, code.count > 0 {
            ko_container.ko_authService.ko_bindInviteCode(parameters: ["code": code]) { _ in }
        }
    }

    /// 处理登录失败的各种分支
    private func ko_handleLoginFailure(_ data: [String: Any]) {
        KoApp.default.ko_inviteCode = nil

        let isAutoLogin = (data["autoLogin"] as? Bool) ?? false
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

        let serverMsg = data["msg"] as? String
        guard let msg = serverMsg, msg.count > 0 else {
            SVProgressHUD.dismiss()
            SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
            return
        }

        self.ko_viewModel.ko_googleTranslate(msg) { m in
            SVProgressHUD.dismiss()
            let displayMsg: String = {
                guard let t = m, t.count > 0 else { return msg }
                return t
            }()
            self.ko_showLoginMessage(displayMsg)
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
        let alert = ko_buildNetworkAlertController()
        present(alert, animated: true)
        ko_netAlert = alert
    }

    /// 构建网络异常弹窗
    private func ko_buildNetworkAlertController() -> UIAlertController {
        let alert = UIAlertController(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            preferredStyle: .alert
        )
        let cancelAction = UIAlertAction(title: "Cancel".ko_localized, style: .cancel)
        let settingsAction = UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            guard let settingsURL = URL(string: UIApplication.openSettingsURLString) else { return }
            UIApplication.shared.open(settingsURL)
        }
        [cancelAction, settingsAction].forEach { alert.addAction($0) }
        return alert
    }
    
    /// 检查网络可用性
    fileprivate func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            DispatchQueue.main.async {
                let connected = (path.status == .satisfied)
                self.ko_applyNetworkState(connected)
                completion(connected)
            }
        }
        ko_monitor.start(queue: DispatchQueue(label: ""))
    }

    /// 更新网络连接状态并清理弹窗
    private func ko_applyNetworkState(_ connected: Bool) {
        ko_netReachable = connected
        guard connected else { return }
        ko_onceHasNetwork = true
        ko_netAlert?.dismiss(animated: true)
        ko_netAlert = nil
    }
}

/// UI布局辅助器，封装常用的SnapKit约束模式
class KoLoginUIAssembler {

    private weak var ko_hostView: UIView?

    init(host: UIView) {
        ko_hostView = host
    }

    /// 全屏铺满父视图
    func ko_pinFullscreen(_ child: UIView) {
        ko_hostView?.addSubview(child)
        child.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }

    /// 底部居中定位
    func ko_pinBottomCenter(_ child: UIView, offset: CGFloat) {
        guard let host = ko_hostView else { return }
        host.addSubview(child)
        child.snp.makeConstraints { make in
            make.centerX.equalToSuperview()
            make.bottom.equalTo(host.snp.bottom).offset(offset)
        }
    }

    /// 居中定位并指定尺寸
    func ko_pinCenter(_ child: UIView, size: CGSize) {
        ko_hostView?.addSubview(child)
        child.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.equalTo(size.width)
            make.height.equalTo(size.height)
        }
    }
}
