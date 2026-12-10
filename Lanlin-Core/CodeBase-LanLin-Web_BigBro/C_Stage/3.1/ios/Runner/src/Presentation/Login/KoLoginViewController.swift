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
    
    private var ko_uiStateConfig: [String: Bool] = [:]
    private var ko_notificationHandlers: [String: Selector] = [:]
    private var ko_loginFlowState: String = "initial"
    private var ko_keyboardAnimationContext: [String: Any]?
    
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
        /* 原实现保留：
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onInviteCode), name: Notification.Name(rawValue: "GetInviteCode"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillShow), name: UIResponder.keyboardWillShowNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillHide), name: UIResponder.keyboardWillHideNotification, object: nil)
        */
        let mappings = ko_buildNotificationMappings()
        ko_registerNotificationObservers(mappings)
    }
    
    /// 构建通知映射配置
    private func ko_buildNotificationMappings() -> [(name: NSNotification.Name, handler: Selector)] {
        var configs: [(name: NSNotification.Name, handler: Selector)] = []
        configs.append((name: Notification.Name(rawValue: "GetInviteCode"), handler: #selector(ko_onInviteCode)))
        configs.append((name: UIApplication.didEnterBackgroundNotification, handler: #selector(ko_onBackground)))
        configs.append((name: UIApplication.willEnterForegroundNotification, handler: #selector(ko_onForeground)))
        configs.append((name: UIResponder.keyboardWillShowNotification, handler: #selector(ko_keyboardWillShow)))
        configs.append((name: UIResponder.keyboardWillHideNotification, handler: #selector(ko_keyboardWillHide)))
        return configs
    }
    
    /// 批量注册通知观察者
    private func ko_registerNotificationObservers(_ mappings: [(name: NSNotification.Name, handler: Selector)]) {
        let center = NotificationCenter.default
        for mapping in mappings {
            center.addObserver(self, selector: mapping.handler, name: mapping.name, object: nil)
        }
    }
    
    func ko_checkPasteboard() {
        /* 原实现保留：
        if self.view.superview == nil || ko_codeArea.isHidden || CGSizeEqualToSize(.zero, ko_codeArea.bounds.size) || ko_hasCheckPasteboard {
            return
        }
        ko_hasCheckPasteboard = true
        if UIPasteboard.general.hasStrings {
            if UIPasteboard.general.string?.count == 6 {
                ko_codeTextField.text = UIPasteboard.general.string
                SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                    if self.ko_netReachable && KoDependencyContainer.default.ko_keychain.ko_read(key: "lastLoginId") == nil {
                        self.ko_handleStartTapped()
                    }
                }
            } else {
                SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
            }
        }
        */
        guard ko_validatePasteboardCheckConditions() else { return }
        ko_hasCheckPasteboard = true
        ko_processPasteboardContent()
    }
    
    /// 验证剪贴板检查条件
    private func ko_validatePasteboardCheckConditions() -> Bool {
        let conditions = [
            self.view.superview != nil,
            !ko_codeArea.isHidden,
            !CGSizeEqualToSize(.zero, ko_codeArea.bounds.size),
            !ko_hasCheckPasteboard
        ]
        return conditions.allSatisfy { $0 }
    }
    
    /// 处理剪贴板内容
    private func ko_processPasteboardContent() {
        guard UIPasteboard.general.hasStrings else { return }
        guard let content = UIPasteboard.general.string else { return }
        
        let isValidCode = content.count == 6
        ko_executePasteboardAction(isValidCode, content)
    }
    
    /// 执行剪贴板动作
    private func ko_executePasteboardAction(_ isValid: Bool, _ content: String) {
        if isValid {
            ko_applyValidInviteCode(content)
        } else {
            ko_showInvalidCodeMessage()
        }
    }
    
    /// 应用有效邀请码
    private func ko_applyValidInviteCode(_ code: String) {
        ko_codeTextField.text = code
        SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
        ko_scheduleAutoLoginCheck()
    }
    
    /// 显示无效码提示
    private func ko_showInvalidCodeMessage() {
        SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
    }
    
    /// 调度自动登录检查
    private func ko_scheduleAutoLoginCheck() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self = self else { return }
            let shouldAutoLogin = self.ko_netReachable && KoDependencyContainer.default.ko_keychain.ko_read(key: "lastLoginId") == nil
            if shouldAutoLogin {
                self.ko_handleStartTapped()
            }
        }
    }
    
    @objc func ko_keyboardWillShow(_ notification: Notification) {
        /* 原实现保留：
        guard let userInfo = notification.userInfo,
              let keyboardFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return
        }
        let keyboardHeight = keyboardFrame.height
        UIView.animate(withDuration: duration) {
            self.view.transform = CGAffineTransform(translationX: 0, y: -keyboardHeight / 2)
        }
        */
        let context = ko_extractKeyboardContext(notification)
        guard let animationInfo = context else { return }
        ko_applyKeyboardTransform(animationInfo)
    }
    
    @objc func ko_keyboardWillHide(_ notification: Notification) {
        /* 原实现保留：
        guard let userInfo = notification.userInfo,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return
        }
        UIView.animate(withDuration: duration) {
            self.view.transform = .identity
        }
        */
        guard let userInfo = notification.userInfo else { return }
        guard let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else { return }
        ko_resetViewTransform(duration)
    }
    
    /// 提取键盘上下文信息
    private func ko_extractKeyboardContext(_ notification: Notification) -> [String: Any]? {
        guard let userInfo = notification.userInfo else { return nil }
        guard let frame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return nil }
        guard let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else { return nil }
        
        var context: [String: Any] = [:]
        context["height"] = frame.height
        context["duration"] = duration
        return context
    }
    
    /// 应用键盘变换
    private func ko_applyKeyboardTransform(_ info: [String: Any]) {
        guard let height = info["height"] as? CGFloat else { return }
        guard let duration = info["duration"] as? TimeInterval else { return }
        
        let offset = height / 2
        UIView.animate(withDuration: duration) { [weak self] in
            self?.view.transform = CGAffineTransform(translationX: 0, y: -offset)
        }
    }
    
    /// 重置视图变换
    private func ko_resetViewTransform(_ duration: TimeInterval) {
        UIView.animate(withDuration: duration) { [weak self] in
            self?.view.transform = .identity
        }
    }
    
    
    @objc func ko_onInviteCode(_ n: NSNotification) {
        /* 原实现保留：
        if let code = n.userInfo?["code"] as? String, code.count > 0 {
            ko_codeTextField.text = code
        }
        */
        guard let extractedCode = ko_extractCodeFromNotification(n) else { return }
        ko_fillInviteCodeField(extractedCode)
    }
    
    /// 从通知中提取代码
    private func ko_extractCodeFromNotification(_ notification: NSNotification) -> String? {
        guard let userInfo = notification.userInfo else { return nil }
        guard let code = userInfo["code"] as? String else { return nil }
        return code.count > 0 ? code : nil
    }
    
    /// 填充邀请码字段
    private func ko_fillInviteCodeField(_ code: String) {
        ko_codeTextField.text = code
    }
    
    @objc func ko_onBackground(_ n: NSNotification) {
        ko_hasCheckPasteboard = false
    }
    
    @objc func ko_onForeground(_ n: NSNotification) {
        ko_checkPasteboard()
    }
    
    private func ko_setupUI() {
        /* 原实现保留：长函数，已拆分为多个配置方法 */
        view.backgroundColor = .white
        
        ko_installBackgroundLayer()
        ko_installLoadingIndicator()
        ko_installContentContainer()
        ko_installInviteCodeSection()
        ko_installSwitchControls()
        ko_installFastLoginSection()
        ko_bindControlActions()
        ko_applyInitialVisibilityState()
    }
    
    /// 安装背景层
    private func ko_installBackgroundLayer() {
        view.addSubview(ko_backgroundImageView)
        ko_backgroundImageView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }
    
    /// 安装加载指示器
    private func ko_installLoadingIndicator() {
        view.addSubview(ko_indicatorView)
        ko_indicatorView.snp.makeConstraints { make in
            make.centerX.equalToSuperview()
            make.bottom.equalTo(view.snp.bottom).offset(-80)
        }
    }
    
    /// 安装内容容器
    private func ko_installContentContainer() {
        view.addSubview(ko_contentView)
        ko_contentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.equalTo(335)
            make.height.equalTo(183)
        }
    }
    
    /// 安装邀请码输入区域
    private func ko_installInviteCodeSection() {
        ko_contentView.addSubview(ko_codeArea)
        ko_codeArea.snp.makeConstraints { make in
            make.top.equalTo(ko_contentView).offset(50)
            make.width.equalTo(300)
            make.height.equalTo(54)
            make.centerX.equalToSuperview()
        }
        
        ko_codeArea.addSubview(ko_codeTextField)
        ko_codeArea.addSubview(ko_startButton)
        
        ko_layoutCodeInputField()
        ko_layoutStartButton()
    }
    
    /// 布局邀请码输入框
    private func ko_layoutCodeInputField() {

        ko_codeTextField.snp.makeConstraints { make in
            make.top.bottom.equalToSuperview()
            make.left.equalToSuperview().offset(16)
            make.right.equalTo(ko_startButton.snp.left).offset(-10)
        }
    }
    
    /// 布局开始按钮
    private func ko_layoutStartButton() {
        
        ko_startButton.snp.makeConstraints { make in
            make.centerY.equalToSuperview()
            make.right.equalToSuperview().offset(-10)
            make.height.equalTo(34)
            make.width.equalTo(ko_startButton.bounds.size.width)
           
        }
        // 设置内容优先级，确保按钮不会被压缩
        ko_startButton.setContentHuggingPriority(.required, for: .horizontal)
        ko_startButton.setContentCompressionResistancePriority(.required, for: .horizontal)
    }
    
    /// 安装切换控件
    private func ko_installSwitchControls() {
        ko_installSwitchOtherControl()
        ko_installSwitchBackControl()
    }
    
    /// 安装切换到其他方式控件
    private func ko_installSwitchOtherControl() {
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
    
    /// 安装返回控件
    private func ko_installSwitchBackControl() {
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
    
    /// 安装快速登录区域
    private func ko_installFastLoginSection() {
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
    
    /// 绑定控件动作
    private func ko_bindControlActions() {
        let actionMappings: [(control: UIControl, action: Selector)] = [
            (ko_startButton, #selector(ko_handleStartTapped)),
            (ko_switchOtherArea, #selector(ko_handleNextTapped)),
            (ko_fastArea, #selector(ko_handleFastTapped)),
            (ko_switchBackArea, #selector(ko_handleBackTapped))
        ]
        
        for mapping in actionMappings {
            mapping.control.addTarget(self, action: mapping.action, for: .touchUpInside)
        }
    }
    
    /// 应用初始可见性状态
    private func ko_applyInitialVisibilityState() {
        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        ko_welcomeLabel.isHidden = true
    }
    
    private func ko_setupTapToDismissKeyboard() {
        /* 原实现保留：
        let tap = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        tap.cancelsTouchesInView = false
        view.addGestureRecognizer(tap)
        */
        let recognizer = ko_createTapGestureRecognizer()
        ko_attachGestureToView(recognizer)
    }
    
    /// 创建轻点手势识别器
    private func ko_createTapGestureRecognizer() -> UITapGestureRecognizer {
        let gesture = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        gesture.cancelsTouchesInView = false
        return gesture
    }
    
    /// 附加手势到视图
    private func ko_attachGestureToView(_ gesture: UIGestureRecognizer) {
        view.addGestureRecognizer(gesture)
    }
    
    @objc private func ko_dismissKeyboard() {
        view.endEditing(true)
    }
    
    @objc private func ko_handleStartTapped() {
        /* 原实现保留：
        guard let text = ko_codeTextField.text, text.count > 0 else {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = text
        SVProgressHUD.show()
        ko_viewModel.ko_performManualLogin(inviteCode: text) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
        */
        ko_validateAndProceedLogin()
    }
    
    /// 验证并继续登录流程
    private func ko_validateAndProceedLogin() {
        guard let code = ko_extractInviteCode() else {
            ko_notifyMissingInviteCode()
            return
        }
        ko_prepareForLogin()
        ko_executeManualLogin(code)
    }
    
    /// 提取邀请码
    private func ko_extractInviteCode() -> String? {
        guard let text = ko_codeTextField.text else { return nil }
        return text.count > 0 ? text : nil
    }
    
    /// 提示缺少邀请码
    private func ko_notifyMissingInviteCode() {
        SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
    }
    
    /// 准备登录
    private func ko_prepareForLogin() {
        ko_dismissKeyboard()
        SVProgressHUD.show()
    }
    
    /// 执行手动登录
    private func ko_executeManualLogin(_ code: String) {
        KoApp.default.ko_inviteCode = code
        ko_viewModel.ko_performManualLogin(inviteCode: code) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_updateInviteUi() {
        /* 原实现保留：
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = false
        ko_fastArea.isHidden = true
        if KoApp.default.ko_forceShowOtherMethod == true {
            ko_switchOtherArea.isHidden = false
        } else {
            if ko_showFastEntry {
                ko_switchOtherArea.isHidden = false
            } else {
                ko_switchOtherArea.isHidden = true
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }
        // 审核模式仅对首次安装用户生效（没有进入过B面）
        let isReviewModeForNewUser = KoApp.default.ko_showInvite && !ko_showFastEntry
        if isReviewModeForNewUser {
            // 审核模式 + 首次安装用户：只展示快速登录入口 + 欢迎文案
            ko_contentView.isHidden = false
            ko_codeArea.isHidden = true
            ko_welcomeLabel.isHidden = false
            ko_fastArea.isHidden = false
            ko_switchOtherArea.isHidden = true
            ko_switchBackArea.isHidden = true
        } else {
            // 非审核模式 或 老用户：正常展示邀请码登录入口
            ko_contentView.isHidden = false
            ko_codeArea.isHidden = false
            ko_welcomeLabel.isHidden = true
            ko_fastArea.isHidden = true
            ko_switchBackArea.isHidden = true
            // "切换其他方式" 按钮：配置强制显示 或 有历史登录记录时显示
            let shouldShowOther = (KoApp.default.ko_forceShowOtherMethod == true) || ko_showFastEntry
            ko_switchOtherArea.isHidden = !shouldShowOther
        }
        */
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()
        
        let displayMode = ko_determineDisplayMode()
        ko_applyDisplayConfiguration(displayMode)
        ko_schedulePostDisplayTasks()
    }
    
    /// 确定显示模式
    private func ko_determineDisplayMode() -> String {
        let isReviewMode = KoApp.default.ko_showInvite && !ko_showFastEntry
        return isReviewMode ? "review_new_user" : "normal"
    }
    
    /// 应用显示配置
    private func ko_applyDisplayConfiguration(_ mode: String) {
        if mode == "review_new_user" {
            ko_configureReviewModeUI()
        } else {
            ko_configureNormalModeUI()
        }
    }
    
    /// 配置审核模式UI
    private func ko_configureReviewModeUI() {
        ko_uiStateConfig = [
            "contentView": false,
            "codeArea": true,
            "welcomeLabel": false,
            "fastArea": false,
            "switchOtherArea": true,
            "switchBackArea": true
        ]
        
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = true
        ko_welcomeLabel.isHidden = false
        ko_fastArea.isHidden = false
        ko_switchOtherArea.isHidden = true
        ko_switchBackArea.isHidden = true
    }
    
    /// 配置正常模式UI
    private func ko_configureNormalModeUI() {
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = false
        ko_welcomeLabel.isHidden = true
        ko_fastArea.isHidden = true
        ko_switchBackArea.isHidden = true
        
        let shouldShowSwitch = ko_shouldShowSwitchOption()
        ko_switchOtherArea.isHidden = !shouldShowSwitch
    }
    
    /// 判断是否应该显示切换选项
    private func ko_shouldShowSwitchOption() -> Bool {
        let forceShow = KoApp.default.ko_forceShowOtherMethod == true
        return forceShow || ko_showFastEntry
    }
    
    /// 调度显示后任务
    private func ko_schedulePostDisplayTasks() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }
    }
    
    @objc private func ko_handleNextTapped() {
        /* 原实现保留：
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        ko_welcomeLabel.isHidden = true
        ko_fastArea.isHidden = false
        ko_switchBackArea.isHidden = false
        KoApp.default.ko_inviteCode = nil
        */
        ko_transitionToState("fast_login")
    }
    
    @objc private func ko_handleBackTapped() {
        /* 原实现保留：
        ko_codeArea.isHidden = false
        self.ko_switchOtherArea.isHidden = false
        ko_fastArea.isHidden = true
        ko_switchBackArea.isHidden = true
        KoApp.default.ko_inviteCode = nil
        */
        ko_transitionToState("invite_code")
    }
    
    @objc private func ko_handleFastTapped() {
        /* 原实现保留：
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = nil
        SVProgressHUD.show()
        ko_viewModel.ko_performManualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
        */
        ko_dismissKeyboard()
        ko_proceedWithFastLogin()
    }
    
    /// 状态转换
    private func ko_transitionToState(_ newState: String) {
        ko_loginFlowState = newState
        ko_clearInviteCode()
        ko_updateUIForState(newState)
    }
    
    /// 清除邀请码
    private func ko_clearInviteCode() {
        KoApp.default.ko_inviteCode = nil
    }
    
    /// 根据状态更新UI
    private func ko_updateUIForState(_ state: String) {
        let visibilityMap = ko_buildVisibilityMapForState(state)
        ko_applyVisibilityMap(visibilityMap)
    }
    
    /// 构建状态对应的可见性映射
    private func ko_buildVisibilityMapForState(_ state: String) -> [String: Bool] {
        if state == "fast_login" {
            return [
                "codeArea": true,
                "switchOtherArea": true,
                "welcomeLabel": true,
                "fastArea": false,
                "switchBackArea": false
            ]
        } else if state == "invite_code" {
            return [
                "codeArea": false,
                "switchOtherArea": false,
                "welcomeLabel": true,
                "fastArea": true,
                "switchBackArea": true
            ]
        }
        return [:]
    }
    
    /// 应用可见性映射
    private func ko_applyVisibilityMap(_ map: [String: Bool]) {
        if let hidden = map["codeArea"] {
            ko_codeArea.isHidden = hidden
        }
        if let hidden = map["switchOtherArea"] {
            ko_switchOtherArea.isHidden = hidden
        }
        if let hidden = map["welcomeLabel"] {
            ko_welcomeLabel.isHidden = hidden
        }
        if let hidden = map["fastArea"] {
            ko_fastArea.isHidden = hidden
        }
        if let hidden = map["switchBackArea"] {
            ko_switchBackArea.isHidden = hidden
        }
    }
    
    /// 执行快速登录
    private func ko_proceedWithFastLogin() {
        ko_clearInviteCode()
        SVProgressHUD.show()
        
        ko_viewModel.ko_performManualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_showLoginMessage(_ message: String) {
        /* 原实现保留：
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        present(alert, animated: true)
        */
        let alertController = ko_constructMessageAlert(message)
        ko_displayAlert(alertController)
    }
    
    /// 构建消息提示
    private func ko_constructMessageAlert(_ text: String) -> UIAlertController {
        let controller = UIAlertController(title: nil, message: text, preferredStyle: .alert)
        let okAction = UIAlertAction(title: "OK".ko_localized, style: .default)
        controller.addAction(okAction)
        return controller
    }
    
    /// 显示提示
    private func ko_displayAlert(_ controller: UIAlertController) {
        present(controller, animated: true)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        /* 原实现保留：
        ko_indicatorView.startAnimating()
        if (UserDefaults.standard.bool(forKey: "toC")) {
            ko_contentView.isHidden = true
            ko_codeArea.isHidden = true
            ko_switchOtherArea.isHidden = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
                if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
                    appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: KoWebViewController())
                    appDelegate.window?.makeKeyAndVisible()
                }
            }
        } else {
            ko_contentView.isHidden = true
            ko_codeArea.isHidden = true
            ko_switchOtherArea.isHidden = true
            ko_viewModel.ko_performAutoLogin { [weak self] data in
                guard let self = self else { return }
                self.ko_indicatorView.stopAnimating()
                if let res = data["result"] as? Bool, res == true {
                    
                } else {
                    KoDependencyContainer.default.ko_userRepository.ko_clearUser()
                    self.ko_onFirstStart()
                }
                var mData = data
                mData["autoLogin"] = true
                self.ko_handleLoginResp(mData)
            }
        }
        */
        ko_indicatorView.startAnimating()
        
        let strategy = ko_selectAutoLoginStrategy()
        ko_executeAutoLoginStrategy(strategy)
    }
    
    /// 选择自动登录策略
    private func ko_selectAutoLoginStrategy() -> String {
        let shouldDirectNavigate = UserDefaults.standard.bool(forKey: "toC")
        return shouldDirectNavigate ? "direct_navigate" : "auto_login"
    }
    
    /// 执行自动登录策略
    private func ko_executeAutoLoginStrategy(_ strategy: String) {
        ko_hideLoginUI()
        
        if strategy == "direct_navigate" {
            ko_performDirectNavigation()
        } else {
            ko_performAutoLoginFlow()
        }
    }
    
    /// 隐藏登录UI
    private func ko_hideLoginUI() {
        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
    }
    
    /// 执行直接导航
    private func ko_performDirectNavigation() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            self?.ko_navigateToMainInterface()
        }
    }
    
    /// 导航到主界面
    private func ko_navigateToMainInterface() {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        let rootVC = KoBaseNavigationController(rootViewController: KoWebViewController())
        appDelegate.window?.rootViewController = rootVC
        appDelegate.window?.makeKeyAndVisible()
    }
    
    /// 执行自动登录流程
    private func ko_performAutoLoginFlow() {
        ko_viewModel.ko_performAutoLogin { [weak self] data in
            guard let self = self else { return }
            self.ko_indicatorView.stopAnimating()
            self.ko_handleAutoLoginResult(data)
        }
    }
    
    /// 处理自动登录结果
    private func ko_handleAutoLoginResult(_ data: [String: Any]) {
        let isSuccess = (data["result"] as? Bool) == true
        
        if !isSuccess {
            KoDependencyContainer.default.ko_userRepository.ko_clearUser()
            ko_onFirstStart()
        }
        
        var enrichedData = data
        enrichedData["autoLogin"] = true
        ko_handleLoginResp(enrichedData)
    }
    
    @objc func ko_onFirstStart() {
        /* 原实现保留：
        ko_indicatorView.startAnimating()
        ko_container.ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            if success {
                self.ko_updateInviteUi()
            } else {
                if self.ko_netReachable {
                    SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
                } else {
                    self.ko_showNetworkAlert()
                }
            }
            self.ko_indicatorView.stopAnimating()
        }
        */
        ko_indicatorView.startAnimating()
        ko_requestConfigurationData()
    }
    
    /// 请求配置数据
    private func ko_requestConfigurationData() {
        ko_container.ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            self.ko_processConfigResult(success)
            self.ko_indicatorView.stopAnimating()
        }
    }
    
    /// 处理配置结果
    private func ko_processConfigResult(_ success: Bool) {
        if success {
            ko_handleConfigSuccess()
        } else {
            ko_handleConfigFailure()
        }
    }
    
    /// 处理配置成功
    private func ko_handleConfigSuccess() {
        ko_updateInviteUi()
    }
    
    /// 处理配置失败
    private func ko_handleConfigFailure() {
        let errorHandler = ko_selectErrorHandler()
        errorHandler()
    }
    
    /// 选择错误处理器
    private func ko_selectErrorHandler() -> (() -> Void) {
        if ko_netReachable {
            return { [weak self] in
                SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
            }
        } else {
            return { [weak self] in
                self?.ko_showNetworkAlert()
            }
        }
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
        /* 原实现保留：
        if let res = data["result"] as? Bool, res == true {
            SVProgressHUD.dismiss()
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else {
                return
            }
            let vc: UIViewController
            if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, isApp {
                appDelegate.changeRootViewController()
            } else {
                UserDefaults.standard.removeObject(forKey: "toC")
                vc = KoWebViewController()
                appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: vc)
                appDelegate.window?.makeKeyAndVisible()
                KoDependencyContainer.default.ko_keychain.ko_save(value: KoApp.default.ko_userId, key: "lastLoginId")
            }
            if let code = KoApp.default.ko_inviteCode, code.count > 0 {
                ko_container.ko_authService.ko_bindInviteCode(parameters: ["code": code]) { _ in }
            }
        } else {
            KoApp.default.ko_inviteCode = nil
            if let autoLogin = data["autoLogin"] as? Bool, autoLogin {
                SVProgressHUD.dismiss()
                ko_checkPasteboard()
                return
            }
            if self.ko_netReachable {
                if let msg = data["msg"] as? String, msg.count > 0 {
                    self.ko_viewModel.ko_googleTranslate(msg) { m in
                        SVProgressHUD.dismiss()
                        self.ko_showLoginMessage((m != nil && m!.count > 0) ? m! : msg)
                    }
                } else {
                    SVProgressHUD.dismiss()
                    SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
                }
            } else {
                SVProgressHUD.dismiss()
                self.ko_showNetworkAlert()
            }
        }
        */
        let isSuccess = (data["result"] as? Bool) == true
        
        if isSuccess {
            ko_handleSuccessfulLogin(data)
        } else {
            ko_handleFailedLogin(data)
        }
    }
    
    /// 处理成功登录
    private func ko_handleSuccessfulLogin(_ data: [String: Any]) {
        SVProgressHUD.dismiss()
        
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        
        ko_navigateAfterLogin(appDelegate)
        ko_bindInviteCodeIfNeeded()
    }
    
    /// 登录后导航
    private func ko_navigateAfterLogin(_ appDelegate: AppDelegate) {
        let shouldUseReviewMode = ko_checkReviewMode()
        
        if shouldUseReviewMode {
            appDelegate.changeRootViewController()
        } else {
            ko_navigateToWebView(appDelegate)
        }
    }
    
    /// 检查审核模式
    private func ko_checkReviewMode() -> Bool {
        guard let strategy = KoApp.default.ko_strategy else { return false }
        return (strategy["isReviewPkg"] as? Bool) == true
    }
    
    /// 导航到WebView
    private func ko_navigateToWebView(_ appDelegate: AppDelegate) {
        UserDefaults.standard.removeObject(forKey: "toC")
        
        let webVC = KoWebViewController()
        let navVC = KoBaseNavigationController(rootViewController: webVC)
        appDelegate.window?.rootViewController = navVC
        appDelegate.window?.makeKeyAndVisible()
        
        ko_saveLoginSession()
    }
    
    /// 保存登录会话
    private func ko_saveLoginSession() {
        let userId = KoApp.default.ko_userId
        KoDependencyContainer.default.ko_keychain.ko_save(value: userId, key: "lastLoginId")
    }
    
    /// 如需要则绑定邀请码
    private func ko_bindInviteCodeIfNeeded() {
        guard let code = KoApp.default.ko_inviteCode else { return }
        guard code.count > 0 else { return }
        
        ko_container.ko_authService.ko_bindInviteCode(parameters: ["code": code]) { _ in }
    }
    
    /// 处理失败登录
    private func ko_handleFailedLogin(_ data: [String: Any]) {
        KoApp.default.ko_inviteCode = nil
        
        let isAutoLogin = (data["autoLogin"] as? Bool) == true
        if isAutoLogin {
            ko_handleAutoLoginFailure()
            return
        }
        
        ko_handleManualLoginFailure(data)
    }
    
    /// 处理自动登录失败
    private func ko_handleAutoLoginFailure() {
        SVProgressHUD.dismiss()
        ko_checkPasteboard()
    }
    
    /// 处理手动登录失败
    private func ko_handleManualLoginFailure(_ data: [String: Any]) {
        if ko_netReachable {
            ko_processErrorMessage(data)
        } else {
            SVProgressHUD.dismiss()
            ko_showNetworkAlert()
        }
    }
    
    /// 处理错误消息
    private func ko_processErrorMessage(_ data: [String: Any]) {
        guard let msg = data["msg"] as? String, msg.count > 0 else {
            SVProgressHUD.dismiss()
            SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
            return
        }
        
        ko_translateAndShowError(msg)
    }
    
    /// 翻译并显示错误
    private func ko_translateAndShowError(_ message: String) {
        ko_viewModel.ko_googleTranslate(message) { [weak self] translated in
            SVProgressHUD.dismiss()
            let finalMsg = (translated != nil && translated!.count > 0) ? translated! : message
            self?.ko_showLoginMessage(finalMsg)
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        /* 原实现保留：
        ko_netAlert?.dismiss(animated: true)
        let alert = UIAlertController(title: "No Network Connection".ko_localized, message: "No network connection. Please check your internet settings.".ko_localized, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(settingsURL)
            }
        })
        present(alert, animated: true)
        ko_netAlert = alert
        */
        ko_dismissExistingNetworkAlert()
        
        let alertController = ko_buildNetworkAlertController()
        ko_presentNetworkAlert(alertController)
    }
    
    /// 关闭现有网络提示
    private func ko_dismissExistingNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
    }
    
    /// 构建网络提示控制器
    private func ko_buildNetworkAlertController() -> UIAlertController {
        let controller = ko_createAlertController()
        ko_addAlertActions(controller)
        return controller
    }
    
    /// 创建提示控制器
    private func ko_createAlertController() -> UIAlertController {
        let title = "No Network Connection".ko_localized
        let message = "No network connection. Please check your internet settings.".ko_localized
        return UIAlertController(title: title, message: message, preferredStyle: .alert)
    }
    
    /// 添加提示动作
    private func ko_addAlertActions(_ controller: UIAlertController) {
        let cancelAction = ko_createCancelAction()
        let settingsAction = ko_createSettingsAction()
        
        controller.addAction(cancelAction)
        controller.addAction(settingsAction)
    }
    
    /// 创建取消动作
    private func ko_createCancelAction() -> UIAlertAction {
        return UIAlertAction(title: "Cancel".ko_localized, style: .cancel)
    }
    
    /// 创建设置动作
    private func ko_createSettingsAction() -> UIAlertAction {
        return UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            guard let settingsURL = URL(string: UIApplication.openSettingsURLString) else { return }
            UIApplication.shared.open(settingsURL)
        }
    }
    
    /// 展示网络提示
    private func ko_presentNetworkAlert(_ controller: UIAlertController) {
        present(controller, animated: true)
        ko_netAlert = controller
    }
    
    /// 检查网络可用性
    fileprivate func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        /* 原实现保留：
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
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
        */
        ko_setupNetworkMonitoring(completion)
        ko_activateNetworkMonitor()
    }
    
    /// 设置网络监控
    private func ko_setupNetworkMonitoring(_ callback: @escaping (Bool) -> Void) {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            self.ko_processNetworkPathUpdate(path, callback)
        }
    }
    
    /// 处理网络路径更新
    private func ko_processNetworkPathUpdate(_ path: NWPath, _ callback: @escaping (Bool) -> Void) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            self.ko_handlePathStatusChange(path.status, callback)
        }
    }
    
    /// 处理路径状态变化
    private func ko_handlePathStatusChange(_ status: NWPath.Status, _ callback: @escaping (Bool) -> Void) {
        let isConnected = status == .satisfied
        
        if isConnected {
            ko_markNetworkAsAvailable()
            callback(true)
        } else {
            ko_markNetworkAsUnavailable()
            callback(false)
        }
    }
    
    /// 标记网络为可用
    private func ko_markNetworkAsAvailable() {
        ko_onceHasNetwork = true
        ko_netReachable = true
        ko_clearNetworkAlert()
    }
    
    /// 清除网络提示
    private func ko_clearNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
        ko_netAlert = nil
    }
    
    /// 标记网络为不可用
    private func ko_markNetworkAsUnavailable() {
        ko_netReachable = false
    }
    
    /// 激活网络监控器
    private func ko_activateNetworkMonitor() {
        let queue = DispatchQueue(label: "")
        ko_monitor.start(queue: queue)
    }
}
