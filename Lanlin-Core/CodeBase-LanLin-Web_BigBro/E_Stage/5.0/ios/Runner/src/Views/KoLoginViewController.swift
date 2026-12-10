import UIKit
import Cartography
import Network

@objcMembers public class KoLoginViewController: UIViewController {

    private let ko_store: KoAppStore
    private let ko_keychain = KoKeychainAdapter.ko_shared
    private let ko_monitor = NWPathMonitor()

    private var ko_hasCheckPasteboard = false
    private var ko_showFastEntry = false
    private var ko_netReachable = false
    private var ko_netAlert: UIAlertController?
    private var ko_handleFirstEnter = false
    private var ko_onceHasNetwork = false

    private lazy var ko_backgroundImageView: UIImageView = {
        let iv = UIImageView(image: UIImage(named: KoApp.default.ko_launchBgName))
        iv.contentMode = .scaleAspectFill
        return iv
    }()

    private let ko_indicatorView: UIActivityIndicatorView = {
        let v = UIActivityIndicatorView(style: .gray)
        v.color = UIColor(red: 0x2b / 255.0, green: 0x91 / 255.0, blue: 0xf9 / 255.0, alpha: 1)
        v.startAnimating()
        return v
    }()

    private let ko_contentView: UIView = {
        let v = UIView()
        v.layer.cornerRadius = 20
        v.backgroundColor = .white
        v.layer.borderWidth = 2
        v.layer.borderColor = UIColor(red: 0x30 / 255.0, green: 0xA3 / 255.0, blue: 0xFF / 255.0, alpha: 1).cgColor
        return v
    }()

    private let ko_codeArea: UIView = {
        let v = UIView()
        v.backgroundColor = UIColor(red: 242 / 255.0, green: 248 / 255.0, blue: 255 / 255.0, alpha: 1.0)
        v.layer.cornerRadius = 27
        v.layer.masksToBounds = true
        return v
    }()

    private let ko_codeTextField: UITextField = {
        let tf = UITextField()
        tf.attributedPlaceholder = NSAttributedString(
            string: "Invitation Code".ko_localized,
            attributes: [
                .foregroundColor: UIColor.black.withAlphaComponent(0.4),
                .font: UIFont.systemFont(ofSize: 16, weight: .semibold)
            ]
        )
        tf.textColor = UIColor.black
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        tf.borderStyle = .none
        return tf
    }()

    private let ko_startButton: UIButton = {
        let btn = UIButton(type: .custom)
        btn.setTitle("Start".ko_localized, for: .normal)
        btn.titleLabel?.font = .systemFont(ofSize: 18, weight: .semibold)
        btn.contentEdgeInsets = UIEdgeInsets(top: 0, left: 20, bottom: 0, right: 20)
        btn.setTitleColor(.white, for: .normal)
        btn.layer.cornerRadius = 17
        btn.backgroundColor = UIColor(red: 33 / 255.0, green: 150 / 255.0, blue: 243 / 255.0, alpha: 1.0)
        btn.sizeToFit()
        return btn
    }()

    private let ko_switchOtherArea: UIButton = {
        return UIButton()
    }()

    private let ko_switchOtherText: UILabel = {
        let tf = UILabel()
        tf.text = "Select Other".ko_localized
        tf.textColor = UIColor(red: 64 / 255.0, green: 64 / 255.0, blue: 64 / 255.0, alpha: 1.0)
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        return tf
    }()

    private let ko_switchOtherIcon: UIImageView = {
        let iv = UIImageView(image: UIImage(systemName: "chevron.right.circle.fill"))
        iv.tintColor = UIColor(red: 33 / 255.0, green: 150 / 255.0, blue: 243 / 255.0, alpha: 1.0)
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()

    private let ko_welcomeLabel: UILabel = {
        let lb = UILabel()
        lb.text = "Ready? Let's go!".ko_localized
        lb.textColor = UIColor(red: 64 / 255.0, green: 64 / 255.0, blue: 64 / 255.0, alpha: 1.0)
        lb.font = UIFont.systemFont(ofSize: 18, weight: .semibold)
        lb.textAlignment = .center
        lb.isHidden = true
        return lb
    }()

    private let ko_fastArea: UIButton = {
        let btn = UIButton()
        btn.backgroundColor = UIColor(red: 33 / 255.0, green: 150 / 255.0, blue: 243 / 255.0, alpha: 1.0)
        btn.isHidden = true
        btn.layer.cornerRadius = 27
        btn.layer.masksToBounds = true
        return btn
    }()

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
    }()

    private let ko_switchBackText: UILabel = {
        let tf = UILabel()
        tf.text = "Invitation Code".ko_localized
        tf.textColor = UIColor(red: 64 / 255.0, green: 64 / 255.0, blue: 64 / 255.0, alpha: 1.0)
        tf.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        return tf
    }()

    private let ko_switchBackIcon: UIImageView = {
        let iv = UIImageView(image: UIImage(systemName: "chevron.left.circle.fill"))
        iv.tintColor = UIColor(red: 33 / 255.0, green: 150 / 255.0, blue: 243 / 255.0, alpha: 1.0)
        iv.setContentCompressionResistancePriority(.required, for: .horizontal)
        return iv
    }()

    // MARK: - Init

    init(store: KoAppStore) {
        self.ko_store = store
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
        self.ko_store = appDelegate.ko_store
        super.init(coder: coder)
    }

    // MARK: - Lifecycle

    public override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupUI()
        ko_setupTapToDismissKeyboard()
        ko_observeKeyboardNotifications()
        ko_registerInviteAndLifecycleNotifications()

        if ko_keychain.ko_read(key: "lastLoginId") != nil {
            ko_showFastEntry = true
        }

        ko_store.ko_dispatch(.config(.getConfig(completion: { _ in })))

        ko_startNetworkMonitor { [weak self] _ in
            guard let self = self else { return }
            guard !self.ko_handleFirstEnter else { return }
            if self.ko_netReachable {
                if !self.ko_handleFirstEnter {
                    self.ko_handleFirstEnter = true
                    self.ko_autoLoginIfNeeded()
                }
            } else {
                if self.ko_onceHasNetwork {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
                        if !(self?.ko_netReachable ?? true) {
                            self?.ko_showNetworkAlert()
                        }
                    }
                }
            }
        }

        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in
            guard let self = self else { return }
            if self.ko_contentView.isHidden == true {
                self.ko_indicatorView.stopAnimating()
                self.ko_updateInviteUi()
            }
        }
    }

    public override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            self?.ko_checkPasteboard()
        }
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    // MARK: - UI Setup

    /// 安装根层级视图（背景、加载器、卡片容器）
    private func ko_installRootLevelViews() {
        view.backgroundColor = .white
        view.addSubview(ko_backgroundImageView)
        constrain(ko_backgroundImageView) { v in
            v.edges == v.superview!.edges
        }
        view.addSubview(ko_indicatorView)
        constrain(ko_indicatorView, view) { indicator, parent in
            indicator.centerX == parent.centerX
            indicator.bottom == parent.bottom - 80
        }
        view.addSubview(ko_contentView)
        constrain(ko_contentView) { v in
            v.center == v.superview!.center
            v.width == 335
            v.height == 183
        }
    }

    /// 安装邀请码输入区域及其内部子视图
    private func ko_installCodeInputArea() {
        ko_contentView.addSubview(ko_codeArea)
        constrain(ko_codeArea, ko_contentView) { area, content in
            area.top == content.top + 50
            area.width == 300
            area.height == 54
            area.centerX == content.centerX
        }
        ko_codeArea.addSubview(ko_codeTextField)
        ko_codeArea.addSubview(ko_startButton)
        constrain(ko_codeTextField, ko_startButton, ko_codeArea) { tf, btn, area in
            tf.top == area.top
            tf.bottom == area.bottom
            tf.left == area.left + 16
            tf.right == btn.left - 10
        }
        constrain(ko_startButton, ko_codeArea) { btn, area in
            btn.centerY == area.centerY
            btn.right == area.right - 10
            btn.height == 34
            btn.width == CGFloat(ko_startButton.bounds.size.width)
        }
    }

    /// 安装切换入口区域（"选择其他"与"返回邀请码"）
    private func ko_installSwitchAreas() {
        ko_contentView.addSubview(ko_switchOtherArea)
        constrain(ko_switchOtherArea, ko_codeArea, ko_contentView) { other, area, content in
            other.top == area.bottom + 25
            other.centerX == content.centerX
            other.width <= area.width
        }
        ko_switchOtherArea.addSubview(ko_switchOtherText)
        constrain(ko_switchOtherText) { v in
            v.left == v.superview!.left
            v.centerY == v.superview!.centerY
        }
        ko_switchOtherArea.addSubview(ko_switchOtherIcon)
        constrain(ko_switchOtherIcon, ko_switchOtherText) { icon, text in
            icon.left == text.right + 8
            icon.right == icon.superview!.right
            icon.centerY == icon.superview!.centerY
            icon.width == 24
            icon.height == 24
        }

        ko_contentView.addSubview(ko_switchBackArea)
        constrain(ko_switchBackArea, ko_codeArea, ko_contentView) { back, area, content in
            back.top == area.top
            back.centerX == content.centerX
            back.width <= area.width
        }
        ko_switchBackArea.addSubview(ko_switchBackText)
        constrain(ko_switchBackText) { v in
            v.right == v.superview!.right
            v.centerY == v.superview!.centerY
        }
        ko_switchBackArea.addSubview(ko_switchBackIcon)
        constrain(ko_switchBackIcon, ko_switchBackText) { icon, text in
            icon.right == text.left - 8
            icon.left == icon.superview!.left
            icon.centerY == icon.superview!.centerY
            icon.width == 24
            icon.height == 24
        }
    }

    /// 安装欢迎语和快速登录区域
    private func ko_installFastEntryArea() {
        ko_contentView.addSubview(ko_welcomeLabel)
        constrain(ko_welcomeLabel, ko_contentView, ko_codeArea) { label, content, area in
            label.top == content.top + 50
            label.centerX == content.centerX
            label.width <= area.width
        }
        ko_contentView.addSubview(ko_fastArea)
        constrain(ko_fastArea, ko_welcomeLabel, ko_codeArea) { fast, welcome, area in
            fast.top == welcome.bottom + 25
            fast.centerX == area.centerX
            fast.width == area.width
            fast.height == area.height
        }
        ko_fastArea.addSubview(ko_fastContentView)
        constrain(ko_fastContentView, ko_fastArea) { content, area in
            content.center == area.center
            content.width <= area.width - 20
        }
        ko_fastContentView.addSubview(ko_fastIcon)
        constrain(ko_fastIcon) { v in
            v.left == v.superview!.left
            v.centerY == v.superview!.centerY
            v.width == 20
            v.height == 20
        }
        ko_fastContentView.addSubview(ko_fastLabel)
        constrain(ko_fastLabel, ko_fastIcon) { label, icon in
            label.left == icon.right + 15
            label.right == label.superview!.right
            label.centerY == label.superview!.centerY
        }
    }

    private func ko_setupUI() {
        ko_installRootLevelViews()
        ko_installCodeInputArea()
        ko_installSwitchAreas()
        ko_installFastEntryArea()

        ko_startButton.addTarget(self, action: #selector(ko_handleStartTapped), for: .touchUpInside)
        ko_switchOtherArea.addTarget(self, action: #selector(ko_handleNextTapped), for: .touchUpInside)
        ko_fastArea.addTarget(self, action: #selector(ko_handleFastTapped), for: .touchUpInside)
        ko_switchBackArea.addTarget(self, action: #selector(ko_handleBackTapped), for: .touchUpInside)

        ko_contentView.isHidden = true
        ko_codeArea.isHidden = true
        ko_switchOtherArea.isHidden = true
        ko_welcomeLabel.isHidden = true
    }

    // MARK: - Keyboard

    private func ko_setupTapToDismissKeyboard() {
        let tap = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        tap.cancelsTouchesInView = false
        view.addGestureRecognizer(tap)
    }

    /// 使用通知名数组批量注册键盘监听
    private func ko_observeKeyboardNotifications() {
        let pairs: [(Selector, NSNotification.Name)] = [
            (#selector(ko_keyboardWillShow), UIResponder.keyboardWillShowNotification),
            (#selector(ko_keyboardWillHide), UIResponder.keyboardWillHideNotification)
        ]
        pairs.forEach { sel, name in
            NotificationCenter.default.addObserver(self, selector: sel, name: name, object: nil)
        }
    }

    @objc private func ko_keyboardWillShow(_ notification: Notification) {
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

    @objc private func ko_keyboardWillHide(_ notification: Notification) {
        guard let userInfo = notification.userInfo,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return
        }
        UIView.animate(withDuration: duration) {
            self.view.transform = .identity
        }
    }

    @objc private func ko_dismissKeyboard() {
        view.endEditing(true)
    }

    // MARK: - Notifications

    /// 以三元组数组驱动，批量注册邀请码与生命周期通知
    private func ko_registerInviteAndLifecycleNotifications() {
        let registrations: [(Selector, NSNotification.Name)] = [
            (#selector(ko_onInviteCode), Notification.Name(rawValue: "GetInviteCode")),
            (#selector(ko_onBackground), UIApplication.didEnterBackgroundNotification),
            (#selector(ko_onForeground), UIApplication.willEnterForegroundNotification)
        ]
        registrations.forEach { sel, name in
            NotificationCenter.default.addObserver(self, selector: sel, name: name, object: nil)
        }
    }

    @objc private func ko_onInviteCode(_ n: Notification) {
        if let code = n.userInfo?["code"] as? String, code.count > 0 {
            ko_codeTextField.text = code
        }
    }

    @objc private func ko_onBackground(_ n: Notification) {
        ko_hasCheckPasteboard = false
    }

    @objc private func ko_onForeground(_ n: Notification) {
        ko_checkPasteboard()
    }

    // MARK: - Pasteboard

    /// 判断剪贴板检查前置条件是否满足
    private func ko_pasteboardCheckIsReady() -> Bool {
        guard view.superview != nil else { return false }
        guard !ko_codeArea.isHidden, !CGSizeEqualToSize(.zero, ko_codeArea.bounds.size) else { return false }
        return !ko_hasCheckPasteboard
    }

    /// 处理剪贴板中读取到的字符串内容
    private func ko_processPasteboardString(_ pasted: String) {
        if pasted.count == 6 {
            ko_codeTextField.text = pasted
            KoHUDAdapter.ko_showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
                guard let self = self else { return }
                if self.ko_netReachable && self.ko_keychain.ko_read(key: "lastLoginId") == nil {
                    self.ko_handleStartTapped()
                }
            }
        } else {
            KoHUDAdapter.ko_showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
        }
    }

    private func ko_checkPasteboard() {
        guard ko_pasteboardCheckIsReady() else { return }
        ko_hasCheckPasteboard = true
        guard UIPasteboard.general.hasStrings, let pasted = UIPasteboard.general.string else { return }
        ko_processPasteboardString(pasted)
    }

    // MARK: - Button Actions

    @objc private func ko_handleStartTapped() {
        guard let text = ko_codeTextField.text, text.count > 0 else {
            KoHUDAdapter.ko_showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        view.endEditing(true)
        KoApp.default.ko_inviteCode = text
        KoHUDAdapter.ko_show()
        ko_store.ko_dispatch(.auth(.manualLogin(inviteCode: text, completion: { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        })))
    }

    /// 以视图显隐状态字典描述切换到快速登录面板的状态变化
    @objc private func ko_handleNextTapped() {
        let visibilityMap: [String: Bool] = [
            "codeArea": true,
            "switchOther": true,
            "welcome": true,
            "fastArea": false,
            "switchBack": false
        ]
        ko_codeArea.isHidden = visibilityMap["codeArea"] ?? true
        ko_switchOtherArea.isHidden = visibilityMap["switchOther"] ?? true
        ko_welcomeLabel.isHidden = visibilityMap["welcome"] ?? true
        ko_fastArea.isHidden = visibilityMap["fastArea"] ?? false
        ko_switchBackArea.isHidden = visibilityMap["switchBack"] ?? false
        KoApp.default.ko_inviteCode = nil
    }

    /// 以视图显隐状态字典描述切回邀请码面板的状态变化
    @objc private func ko_handleBackTapped() {
        let visibilityMap: [String: Bool] = [
            "codeArea": false,
            "switchOther": false,
            "fastArea": true,
            "switchBack": true
        ]
        ko_codeArea.isHidden = visibilityMap["codeArea"] ?? false
        ko_switchOtherArea.isHidden = visibilityMap["switchOther"] ?? false
        ko_fastArea.isHidden = visibilityMap["fastArea"] ?? true
        ko_switchBackArea.isHidden = visibilityMap["switchBack"] ?? true
        KoApp.default.ko_inviteCode = nil
    }

    @objc private func ko_handleFastTapped() {
        view.endEditing(true)
        KoApp.default.ko_inviteCode = nil
        KoHUDAdapter.ko_show()
        ko_store.ko_dispatch(.auth(.manualLogin(inviteCode: nil, completion: { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        })))
    }

    // MARK: - Auto Login

    /// 处理 toC 模式下的直接跳转
    private func ko_handleToCMode() {
        [ko_contentView, ko_codeArea, ko_switchOtherArea].forEach { $0.isHidden = true }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            self?.ko_methonSwitchToWebView(bindMap: nil)
        }
    }

    /// 处理常规自动登录流程
    private func ko_handleAutoLoginFlow() {
        [ko_contentView, ko_codeArea, ko_switchOtherArea].forEach { $0.isHidden = true }
        ko_store.ko_dispatch(.auth(.autoLogin(completion: { [weak self] data in
            guard let self = self else { return }
            self.ko_indicatorView.stopAnimating()
            if let res = data["result"] as? Bool, res == true {
            } else {
                self.ko_store.ko_dispatch(.auth(.clearSession))
                self.ko_onFirstStart()
            }
            var mData = data
            mData["autoLogin"] = true
            self.ko_handleLoginResp(mData)
        })))
    }

    private func ko_autoLoginIfNeeded() {
        ko_indicatorView.startAnimating()
        if KoStorageAdapter.ko_shared.ko_loadBool(forKey: "toC") {
            ko_handleToCMode()
        } else {
            ko_handleAutoLoginFlow()
        }
    }

    private func ko_onFirstStart() {
        ko_indicatorView.startAnimating()
        ko_store.ko_dispatch(.config(.getConfig(completion: { [weak self] success in
            guard let self = self else { return }
            if success {
                self.ko_updateInviteUi()
            } else {
                if self.ko_netReachable {
                    KoHUDAdapter.ko_showInfo(withStatus: "No Internet Connection".ko_localized)
                } else {
                    self.ko_showNetworkAlert()
                }
                self.ko_updateInviteUi()
            }
            self.ko_indicatorView.stopAnimating()
        })))
    }

    // MARK: - Login Response

    /// 处理登录成功后的跳转与邀请码绑定
    private func ko_handleLoginSuccess() {
        KoHUDAdapter.ko_dismiss()
        let ko_isReviewPkg = (KoApp.default.ko_strategy?["isReviewPkg"] as? Bool) == true
        if ko_isReviewPkg {
            (UIApplication.shared.delegate as? AppDelegate)?.changeRootViewController()
        } else {
            KoStorageAdapter.ko_shared.ko_remove(forKey: "toC")
            ko_methonSwitchToWebView(bindMap: nil)
            ko_keychain.ko_save(value: KoApp.default.ko_userId, key: "lastLoginId")
        }
        if let code = KoApp.default.ko_inviteCode, code.count > 0 {
            ko_store.ko_dispatch(.auth(.bindInviteCode(parameters: ["code": code], completion: { _ in })))
        }
    }

    /// 处理登录失败后的错误展示
    private func ko_handleLoginFailure(_ data: [String: Any]) {
        KoApp.default.ko_inviteCode = nil
        if let autoLogin = data["autoLogin"] as? Bool, autoLogin {
            KoHUDAdapter.ko_dismiss()
            ko_checkPasteboard()
            return
        }
        guard ko_netReachable else {
            KoHUDAdapter.ko_dismiss()
            ko_showNetworkAlert()
            return
        }
        guard let msg = data["msg"] as? String, msg.count > 0 else {
            KoHUDAdapter.ko_dismiss()
            KoHUDAdapter.ko_showInfo(withStatus: "No Internet Connection".ko_localized)
            return
        }
        ko_googleTranslate(msg) { [weak self] m in
            guard let self = self else { return }
            KoHUDAdapter.ko_dismiss()
            let shown = (m != nil && m!.count > 0) ? m! : msg
            self.ko_showLoginMessage(shown)
        }
    }

    private func ko_handleLoginResp(_ data: [String: Any]) {
        if let res = data["result"] as? Bool, res == true {
            ko_handleLoginSuccess()
        } else {
            ko_handleLoginFailure(data)
        }
    }

    // MARK: - Invite UI

    /// 根据是否为审核新用户模式，返回各控件的显隐状态包装
    private func ko_resolveInviteVisibility() -> [String: Bool] {
        let ko_isReviewModeForNewUser = KoApp.default.ko_showInvite && !ko_showFastEntry
        let shouldShowOther = KoApp.default.ko_forceShowOtherMethod == true || ko_showFastEntry
        if ko_isReviewModeForNewUser {
            return [
                "content": false,
                "codeArea": true,
                "welcome": false,
                "fastArea": false,
                "switchOther": true,
                "switchBack": true
            ]
        } else {
            return [
                "content": false,
                "codeArea": false,
                "welcome": true,
                "fastArea": true,
                "switchOther": !shouldShowOther,
                "switchBack": true
            ]
        }
    }

    private func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()

        let hidden = ko_resolveInviteVisibility()
        ko_contentView.isHidden = hidden["content"] ?? false
        ko_codeArea.isHidden = hidden["codeArea"] ?? false
        ko_welcomeLabel.isHidden = hidden["welcome"] ?? true
        ko_fastArea.isHidden = hidden["fastArea"] ?? true
        ko_switchOtherArea.isHidden = hidden["switchOther"] ?? true
        ko_switchBackArea.isHidden = hidden["switchBack"] ?? true

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }

        view.setNeedsLayout()
        view.layoutIfNeeded()
        DispatchQueue.main.async { [weak self] in
            self?.view.setNeedsLayout()
            self?.view.layoutIfNeeded()
        }
    }

    // MARK: - Alerts

    private func ko_showLoginMessage(_ message: String) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        present(alert, animated: true)
    }

    /// 使用 Builder 风格的 Action 数组构建网络断开提示弹窗
    private func ko_showNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
        let alert = UIAlertController(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            preferredStyle: .alert
        )
        let actions: [UIAlertAction] = [
            UIAlertAction(title: "Cancel".ko_localized, style: .cancel),
            UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
                if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                    UIApplication.shared.open(settingsURL)
                }
            }
        ]
        actions.forEach { alert.addAction($0) }
        present(alert, animated: true)
        ko_netAlert = alert
    }

    // MARK: - Network Monitor

    /// 根据网络路径状态路由到对应处理分支
    private func ko_routeNetworkPath(_ path: NWPath, completion: @escaping (Bool) -> Void) {
        if path.status == .satisfied {
            ko_onceHasNetwork = true
            ko_netReachable = true
            ko_netAlert?.dismiss(animated: true)
            ko_netAlert = nil
            completion(true)
        } else {
            ko_netReachable = false
            completion(false)
        }
    }

    private func ko_startNetworkMonitor(completion: @escaping (Bool) -> Void) {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            DispatchQueue.main.async {
                self.ko_routeNetworkPath(path, completion: completion)
            }
        }
        ko_monitor.start(queue: DispatchQueue(label: "loginvc.network.path"))
    }

    // MARK: - Google Translate

    /// 构建 Google Translate 请求 URL
    private func ko_buildTranslateURL(content: String, targetLanguage: String) -> URL? {
        var urlComponents = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        urlComponents?.queryItems = [
            URLQueryItem(name: "key", value: KoApp.default.ko_googleKey),
            URLQueryItem(name: "target", value: targetLanguage),
            URLQueryItem(name: "q", value: content),
            URLQueryItem(name: "format", value: "text")
        ]
        return urlComponents?.url
    }

    /// 从 Google Translate 响应数据中解析第一条翻译结果
    private func ko_parseTranslateResponse(_ data: Data) -> String? {
        guard let json = KoJSONAdapter.ko_toDictFromData(data),
              let dataDict = json["data"] as? [String: Any],
              let translations = dataDict["translations"] as? [[String: Any]] else {
            return nil
        }
        for translation in translations {
            if let translatedText = translation["translatedText"] as? String {
                return translatedText.isEmpty ? nil : translatedText
            }
        }
        return nil
    }

    private func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        guard KoApp.default.ko_googleKey.count > 0 else {
            completion(nil)
            return
        }
        let targetLanguage = KoLanguageManager().ko_currentLanguageCode
        guard let url = ko_buildTranslateURL(content: content, targetLanguage: targetLanguage) else {
            completion(nil)
            return
        }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 5
        let task = URLSession.shared.dataTask(with: request) { [weak self] data, _, error in
            if error != nil {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            guard let data = data else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            let translated = self?.ko_parseTranslateResponse(data)
            DispatchQueue.main.async { completion(translated ?? nil) }
        }
        task.resume()
    }

    // MARK: - Navigation

    func ko_methonSwitchToWebView(bindMap: [String: Any]?) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            let factory = KoViewControllerFactory(store: self.ko_store)
            factory.ko_methonSwitchToWebView(bindMap: bindMap)
        }
    }
}
