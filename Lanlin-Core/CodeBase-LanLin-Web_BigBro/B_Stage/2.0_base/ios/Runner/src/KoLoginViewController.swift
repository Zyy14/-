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
        
        KoAPIClient.ko_getConfig { _ in
            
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
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onInviteCode), name: Notification.Name(rawValue: "GetInviteCode"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillShow), name: UIResponder.keyboardWillShowNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillHide), name: UIResponder.keyboardWillHideNotification, object: nil)
    }
    
    func ko_checkPasteboard() {
        if self.view.superview == nil || ko_codeArea.isHidden || CGSizeEqualToSize(.zero, ko_codeArea.bounds.size) || ko_hasCheckPasteboard {
            return
        }
        ko_hasCheckPasteboard = true
        if UIPasteboard.general.hasStrings {
            if UIPasteboard.general.string?.count == 6 {
                ko_codeTextField.text = UIPasteboard.general.string
                SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                    if self.ko_netReachable && KoApp.default.ko_readKeychain(key: "lastLoginId") == nil {
                        self.ko_handleStartTapped()
                    }
                }
            } else {
                SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
            }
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
        
        ko_startButton.addTarget(self, action: #selector(ko_handleStartTapped), for: .touchUpInside)
        ko_switchOtherArea.addTarget(self, action: #selector(ko_handleNextTapped), for: .touchUpInside)
        ko_fastArea.addTarget(self, action: #selector(ko_handleFastTapped), for: .touchUpInside)
        ko_switchBackArea.addTarget(self, action: #selector(ko_handleBackTapped), for: .touchUpInside)
        
        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        ko_welcomeLabel.isHidden = true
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
        guard let text = ko_codeTextField.text, text.count > 0 else {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = text
        SVProgressHUD.show()
        KoAPIClient.ko_manualLogin(value: text) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_updateInviteUi() {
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
        self.ko_switchOtherArea.isHidden = false
        ko_fastArea.isHidden = true
        ko_switchBackArea.isHidden = true
        KoApp.default.ko_inviteCode = nil
    }
    
    @objc private func ko_handleFastTapped() {
        ko_dismissKeyboard()
        KoApp.default.ko_inviteCode = nil
        SVProgressHUD.show()
        KoAPIClient.ko_manualLogin(value: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    private func ko_showLoginMessage(_ message: String) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        present(alert, animated: true)
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        ko_indicatorView.startAnimating()
        if (UserDefaults.standard.bool(forKey: "toC")) {
            ko_contentView.isHidden = true
            ko_codeArea.isHidden = true
            ko_switchOtherArea.isHidden = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
                if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
                    appDelegate.window?.rootViewController = KoNavigationController(rootViewController: KoWebViewController())
                    appDelegate.window?.makeKeyAndVisible()
                }
            }
        } else {
            ko_contentView.isHidden = true
            ko_codeArea.isHidden = true
            ko_switchOtherArea.isHidden = true
            KoAPIClient.ko_autoLogin { [weak self] data in
                guard let self = self else { return }
                self.ko_indicatorView.stopAnimating()
                if let res = data["result"] as? Bool, res == true {
                    
                } else {
                    KoApp.default.ko_clearLoginData()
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
        KoAPIClient.ko_getConfig { [weak self] success in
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
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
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
                appDelegate.window?.rootViewController = KoNavigationController(rootViewController: vc)
                appDelegate.window?.makeKeyAndVisible()
                KoApp.default.ko_saveKeychain(key: "lastLoginId", value: KoApp.default.ko_userId)
            }
            if let code = KoApp.default.ko_inviteCode, code.count > 0 {
                KoAPIClient.ko_bindInviteCode(["code": code]) { _ in }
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
                    KoLoginViewController.ko_googleTranslate(msg) { m in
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
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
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
    
    static func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        if KoApp.default.ko_googleKey.count <= 0 {
            completion(nil)
            return
        }
        
        let targetLanguage = KoLanguageManager.default.ko_getCurrentLanguageCode()
        
        var urlComponents = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        urlComponents?.queryItems = [
            URLQueryItem(name: "key", value: KoApp.default.ko_googleKey),
            URLQueryItem(name: "target", value: targetLanguage),
            URLQueryItem(name: "q", value: content),
            URLQueryItem(name: "format", value: "text")
        ]
        
        guard let url = urlComponents?.url else {
            completion(nil)
            return
        }
        
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 5
        
        let task = URLSession.shared.dataTask(with: request) { data, response, error in
            if let _ = error {
                DispatchQueue.main.async {
                    completion(nil)
                }
                return
            }
            
            guard let data = data else {
                DispatchQueue.main.async {
                    completion(nil)
                }
                return
            }
            
            do {
                if let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let dataDict = json["data"] as? [String: Any],
                   let translations = dataDict["translations"] as? [[String: Any]] {
                    
                    var resultString = ""
                    for translation in translations {
                        if let translatedText = translation["translatedText"] as? String {
                            resultString = translatedText
                            break
                        }
                    }
                    
                    DispatchQueue.main.async {
                        completion(resultString.isEmpty ? nil : resultString)
                    }
                } else {
                    DispatchQueue.main.async {
                        completion(nil)
                    }
                }
            } catch {
                DispatchQueue.main.async {
                    completion(nil)
                }
            }
        }
        
        task.resume()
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
