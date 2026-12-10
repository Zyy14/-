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
        let nc = NotificationCenter.default
        var pairs: [(Notification.Name, Selector)] = []
        pairs.append((Notification.Name(rawValue: "GetInviteCode"), #selector(ko_onInviteCode)))
        pairs.append((UIApplication.didEnterBackgroundNotification, #selector(ko_onBackground)))
        pairs.append((UIApplication.willEnterForegroundNotification, #selector(ko_onForeground)))
        pairs.append((UIResponder.keyboardWillShowNotification, #selector(ko_keyboardWillShow)))
        pairs.append((UIResponder.keyboardWillHideNotification, #selector(ko_keyboardWillHide)))
        for item in pairs {
            nc.addObserver(self, selector: item.1, name: item.0, object: nil)
        }
    }
    
    func ko_checkPasteboard() {
        let skip: Bool = (self.view.superview == nil) || ko_codeArea.isHidden || CGSizeEqualToSize(.zero, ko_codeArea.bounds.size) || ko_hasCheckPasteboard
        if skip { return }
        ko_hasCheckPasteboard = true
        let pb = UIPasteboard.general
        guard pb.hasStrings else { return }
        let raw: String? = pb.string
        let len = raw?.count ?? 0
        if len == 6 {
            ko_codeTextField.text = raw
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                let canAutoStart = self.ko_netReachable && KoDependencyContainer.default.ko_keychain.ko_read(key: "lastLoginId") == nil
                if canAutoStart { self.ko_handleStartTapped() }
            }
        } else {
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
        }
    }
    
    @objc func ko_keyboardWillShow(_ notification: Notification) {
        let userInfo = notification.userInfo
        let frameOpt = userInfo?[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect
        let durationOpt = userInfo?[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval
        guard let frame = frameOpt, let duration = durationOpt else { return }
        let offsetY = -frame.height / 2
        let transform = CGAffineTransform(translationX: 0, y: offsetY)
        UIView.animate(withDuration: duration) {
            self.view.transform = transform
        }
    }
    
    @objc func ko_keyboardWillHide(_ notification: Notification) {
        let userInfo = notification.userInfo
        let durationOpt = userInfo?[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval
        guard let duration = durationOpt else { return }
        UIView.animate(withDuration: duration) {
            self.view.transform = .identity
        }
    }
    
    
    @objc func ko_onInviteCode(_ n: NSNotification) {
        let info = n.userInfo
        let code = info?["code"] as? String
        if let c = code, c.count > 0 {
            ko_codeTextField.text = c
        }
    }
    
    @objc func ko_onBackground(_ n: NSNotification) {
        ko_hasCheckPasteboard = false
    }
    
    @objc func ko_onForeground(_ n: NSNotification) {
        ko_checkPasteboard()
    }
    
    /// 根视图层背景、指示器、内容容器布局
    private func ko_applyRootLayerLayout() {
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
    }
    
    /// 邀请码区、切换按钮、欢迎语、快速入口等子视图布局
    private func ko_applyContentSubviewsLayout() {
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
    
    /// 绑定按钮事件与初始可见性
    private func ko_bindLoginActionsAndVisibility() {
        ko_startButton.addTarget(self, action: #selector(ko_handleStartTapped), for: .touchUpInside)
        ko_switchOtherArea.addTarget(self, action: #selector(ko_handleNextTapped), for: .touchUpInside)
        ko_fastArea.addTarget(self, action: #selector(ko_handleFastTapped), for: .touchUpInside)
        ko_switchBackArea.addTarget(self, action: #selector(ko_handleBackTapped), for: .touchUpInside)
        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        ko_welcomeLabel.isHidden = true
    }
    
    private func ko_setupUI() {
        ko_applyRootLayerLayout()
        ko_applyContentSubviewsLayout()
        ko_bindLoginActionsAndVisibility()
    }
    
    private func ko_setupTapToDismissKeyboard() {
        let tap = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        view.addGestureRecognizer(tap)
        tap.cancelsTouchesInView = false
    }
    
    @objc private func ko_dismissKeyboard() {
        view.endEditing(true)
    }
    
    @objc private func ko_handleStartTapped() {
        let text = ko_codeTextField.text
        let hasValidCode = (text != nil) && (text?.count ?? 0) > 0
        if !hasValidCode {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = text
        SVProgressHUD.show()
        ko_viewModel.ko_performManualLogin(inviteCode: text!) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    /// 审核模式 + 首次安装用户：只展示快速登录入口与欢迎文案
    private func ko_applyReviewModeVisibility() {
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = true
        ko_welcomeLabel.isHidden = false
        ko_fastArea.isHidden = false
        ko_switchOtherArea.isHidden = true
        ko_switchBackArea.isHidden = true
    }
    
    /// 非审核或老用户：邀请码入口可见性，showOther 为是否显示“切换其他方式”
    private func ko_applyNormalModeVisibility(showOther: Bool) {
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = false
        ko_welcomeLabel.isHidden = true
        ko_fastArea.isHidden = true
        ko_switchBackArea.isHidden = true
        ko_switchOtherArea.isHidden = !showOther
    }
    
    private func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = false
        ko_fastArea.isHidden = true
        let forceOther = KoApp.default.ko_forceShowOtherMethod == true
        ko_switchOtherArea.isHidden = !(forceOther || ko_showFastEntry)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }
        // 审核模式仅对首次安装用户生效（没有进入过B面）
        let isReviewModeForNewUser = KoApp.default.ko_showInvite && !ko_showFastEntry
        if isReviewModeForNewUser {
            ko_applyReviewModeVisibility()
        } else {
            let shouldShowOther = (KoApp.default.ko_forceShowOtherMethod == true) || ko_showFastEntry
            ko_applyNormalModeVisibility(showOther: shouldShowOther)
        }
    }
    
    @objc private func ko_handleNextTapped() {
        KoApp.default.ko_inviteCode = nil
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        ko_welcomeLabel.isHidden = true
        ko_fastArea.isHidden = false
        ko_switchBackArea.isHidden = false
    }
    
    @objc private func ko_handleBackTapped() {
        KoApp.default.ko_inviteCode = nil
        ko_codeArea.isHidden = false
        ko_switchOtherArea.isHidden = false
        ko_fastArea.isHidden = true
        ko_switchBackArea.isHidden = true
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
        let action = UIAlertAction(title: "OK".ko_localized, style: .default)
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(action)
        present(alert, animated: true)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        ko_indicatorView.startAnimating()
        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        let toC = UserDefaults.standard.bool(forKey: "toC")
        if toC {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
                if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
                    appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: KoWebViewController())
                    appDelegate.window?.makeKeyAndVisible()
                }
            }
        } else {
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
    }
    
    @objc func ko_onFirstStart() {
        ko_indicatorView.startAnimating()
        ko_container.ko_configService.ko_getConfig { [weak self] success in
            guard let self = self else { return }
            defer { self.ko_indicatorView.stopAnimating() }
            if success {
                self.ko_updateInviteUi()
            } else {
                if self.ko_netReachable {
                    SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
                } else {
                    self.ko_showNetworkAlert()
                }
            }
        }
    }
    
    /// 登录成功分支：切根控制器、保存 keychain、绑定邀请码
    private func ko_handleLoginSuccess() {
        SVProgressHUD.dismiss()
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool
        if isApp == true {
            appDelegate.changeRootViewController()
        } else {
            UserDefaults.standard.removeObject(forKey: "toC")
            let vc = KoWebViewController()
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: vc)
            appDelegate.window?.makeKeyAndVisible()
            KoDependencyContainer.default.ko_keychain.ko_save(value: KoApp.default.ko_userId, key: "lastLoginId")
        }
        let code = KoApp.default.ko_inviteCode
        if (code != nil) && (code?.count ?? 0) > 0 {
            var params: [String: String] = [:]
            params["code"] = code!
            ko_container.ko_authService.ko_bindInviteCode(parameters: params) { _ in }
        }
    }
    
    /// 登录失败分支：根据 autoLogin、网络状态展示提示或剪贴板
    private func ko_handleLoginFailure(data: [String: Any], autoLogin: Bool) {
        KoApp.default.ko_inviteCode = nil
        if autoLogin {
            SVProgressHUD.dismiss()
            ko_checkPasteboard()
            return
        }
        if ko_netReachable {
            let msg = data["msg"] as? String
            let hasMsg = (msg != nil) && (msg?.count ?? 0) > 0
            if hasMsg, let m = msg {
                ko_viewModel.ko_googleTranslate(m) { [weak self] translated in
                    guard let self = self else { return }
                    SVProgressHUD.dismiss()
                    let text = (translated != nil && translated!.count > 0) ? translated! : m
                    self.ko_showLoginMessage(text)
                }
            } else {
                SVProgressHUD.dismiss()
                SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
            }
        } else {
            SVProgressHUD.dismiss()
            ko_showNetworkAlert()
        }
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
        let res = data["result"] as? Bool
        if res == true {
            ko_handleLoginSuccess()
        } else {
            let autoLogin = (data["autoLogin"] as? Bool) ?? false
            ko_handleLoginFailure(data: data, autoLogin: autoLogin)
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
        let title = "No Network Connection".ko_localized
        let message = "No network connection. Please check your internet settings.".ko_localized
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        let openAction = UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            let urlStr = UIApplication.openSettingsURLString
            if let settingsURL = URL(string: urlStr) {
                UIApplication.shared.open(settingsURL)
            }
        }
        alert.addAction(openAction)
        present(alert, animated: true)
        ko_netAlert = alert
    }
    
    /// 检查网络可用性
    fileprivate func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            let satisfied = path.status == .satisfied
            DispatchQueue.main.async {
                if satisfied {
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
