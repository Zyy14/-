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

    private func ko_setupUI() {
        view.backgroundColor = .white

        let hierarchy: [(UIView, UIView)] = [
            (ko_backgroundImageView, view),
            (ko_indicatorView, view),
            (ko_contentView, view),
            (ko_codeArea, ko_contentView),
            (ko_codeTextField, ko_codeArea),
            (ko_startButton, ko_codeArea),
            (ko_switchOtherArea, ko_contentView),
            (ko_switchOtherText, ko_switchOtherArea),
            (ko_switchOtherIcon, ko_switchOtherArea),
            (ko_switchBackArea, ko_contentView),
            (ko_switchBackText, ko_switchBackArea),
            (ko_switchBackIcon, ko_switchBackArea),
            (ko_welcomeLabel, ko_contentView),
            (ko_fastArea, ko_contentView),
            (ko_fastContentView, ko_fastArea),
            (ko_fastIcon, ko_fastContentView),
            (ko_fastLabel, ko_fastContentView),
        ]
        hierarchy.forEach { $0.1.addSubview($0.0) }

        ko_layoutCodeEntry()
        ko_layoutQuickEntry()
        ko_layoutSwitchControls()

        ko_startButton.addTarget(self, action: #selector(ko_handleStartTapped), for: .touchUpInside)
        ko_switchOtherArea.addTarget(self, action: #selector(ko_handleNextTapped), for: .touchUpInside)
        ko_fastArea.addTarget(self, action: #selector(ko_handleFastTapped), for: .touchUpInside)
        ko_switchBackArea.addTarget(self, action: #selector(ko_handleBackTapped), for: .touchUpInside)

        [ko_contentView, ko_codeArea, ko_switchOtherArea, ko_welcomeLabel].forEach { $0.isHidden = true }
    }

    /// 邀请码输入区域及根视图布局
    private func ko_layoutCodeEntry() {
        constrain(ko_backgroundImageView) { v in
            v.edges == v.superview!.edges
        }
        constrain(ko_indicatorView, view) { indicator, parent in
            indicator.centerX == parent.centerX
            indicator.bottom == parent.bottom - 80
        }
        constrain(ko_contentView) { v in
            v.center == v.superview!.center
            v.width == 335
            v.height == 183
        }
        constrain(ko_codeArea, ko_contentView) { area, content in
            area.top == content.top + 50
            area.width == 300
            area.height == 54
            area.centerX == content.centerX
        }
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

    /// 快速登录区域布局
    private func ko_layoutQuickEntry() {
        constrain(ko_welcomeLabel, ko_contentView, ko_codeArea) { label, content, area in
            label.top == content.top + 50
            label.centerX == content.centerX
            label.width <= area.width
        }
        constrain(ko_fastArea, ko_welcomeLabel, ko_codeArea) { fast, welcome, area in
            fast.top == welcome.bottom + 25
            fast.centerX == area.centerX
            fast.width == area.width
            fast.height == area.height
        }
        constrain(ko_fastContentView, ko_fastArea) { content, area in
            content.center == area.center
            content.width <= area.width - 20
        }
        constrain(ko_fastIcon) { v in
            v.left == v.superview!.left
            v.centerY == v.superview!.centerY
            v.width == 20
            v.height == 20
        }
        constrain(ko_fastLabel, ko_fastIcon) { label, icon in
            label.left == icon.right + 15
            label.right == label.superview!.right
            label.centerY == label.superview!.centerY
        }
    }

    /// 切换按钮组布局
    private func ko_layoutSwitchControls() {
        constrain(ko_switchOtherArea, ko_codeArea, ko_contentView) { other, area, content in
            other.top == area.bottom + 25
            other.centerX == content.centerX
            other.width <= area.width
        }
        constrain(ko_switchOtherText) { v in
            v.left == v.superview!.left
            v.centerY == v.superview!.centerY
        }
        constrain(ko_switchOtherIcon, ko_switchOtherText) { icon, text in
            icon.left == text.right + 8
            icon.right == icon.superview!.right
            icon.centerY == icon.superview!.centerY
            icon.width == 24
            icon.height == 24
        }
        constrain(ko_switchBackArea, ko_codeArea, ko_contentView) { back, area, content in
            back.top == area.top
            back.centerX == content.centerX
            back.width <= area.width
        }
        constrain(ko_switchBackText) { v in
            v.right == v.superview!.right
            v.centerY == v.superview!.centerY
        }
        constrain(ko_switchBackIcon, ko_switchBackText) { icon, text in
            icon.right == text.left - 8
            icon.left == icon.superview!.left
            icon.centerY == icon.superview!.centerY
            icon.width == 24
            icon.height == 24
        }
    }

    // MARK: - Keyboard

    private func ko_setupTapToDismissKeyboard() {
        let tap = UITapGestureRecognizer(target: self, action: #selector(ko_dismissKeyboard))
        tap.cancelsTouchesInView = false
        view.addGestureRecognizer(tap)
    }

    private func ko_observeKeyboardNotifications() {
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillShow), name: UIResponder.keyboardWillShowNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillHide), name: UIResponder.keyboardWillHideNotification, object: nil)
    }

    @objc private func ko_keyboardWillShow(_ notification: Notification) {
        guard let info = notification.userInfo else { return }
        guard let rect = info[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return }
        guard let interval = info[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else { return }
        let target = CGAffineTransform(translationX: 0, y: -rect.height / 2)
        UIView.animate(withDuration: interval) {
            self.view.transform = target
        }
    }

    @objc private func ko_keyboardWillHide(_ notification: Notification) {
        let animDuration = notification.userInfo?[UIResponder.keyboardAnimationDurationUserInfoKey]
        guard let dur = animDuration as? TimeInterval else { return }
        UIView.animate(withDuration: dur) {
            self.view.transform = .identity
        }
    }

    @objc private func ko_dismissKeyboard() {
        view.endEditing(true)
    }

    // MARK: - Notifications

    private func ko_registerInviteAndLifecycleNotifications() {
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onInviteCode), name: Notification.Name(rawValue: "GetInviteCode"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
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

    private func ko_checkPasteboard() {
        guard view.superview != nil else { return }
        guard !ko_codeArea.isHidden, !CGSizeEqualToSize(.zero, ko_codeArea.bounds.size) else { return }
        guard !ko_hasCheckPasteboard else { return }
        ko_hasCheckPasteboard = true
        guard UIPasteboard.general.hasStrings else { return }
        let clipText = UIPasteboard.general.string
        guard clipText?.count == 6 else {
            KoHUDAdapter.ko_showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
            return
        }
        ko_codeTextField.text = clipText
        KoHUDAdapter.ko_showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self = self else { return }
            if self.ko_netReachable && self.ko_keychain.ko_read(key: "lastLoginId") == nil {
                self.ko_handleStartTapped()
            }
        }
    }

    // MARK: - Button Actions

    @objc private func ko_handleStartTapped() {
        guard let text = ko_codeTextField.text, text.count > 0 else {
            KoHUDAdapter.ko_showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        ko_performLogin(text)
    }

    @objc private func ko_handleNextTapped() {
        KoApp.default.ko_inviteCode = nil
        let hidden: [UIView] = [ko_codeArea, ko_switchOtherArea, ko_welcomeLabel]
        let visible: [UIView] = [ko_fastArea, ko_switchBackArea]
        hidden.forEach { $0.isHidden = true }
        visible.forEach { $0.isHidden = false }
    }

    @objc private func ko_handleBackTapped() {
        KoApp.default.ko_inviteCode = nil
        let pairs: [(UIView, Bool)] = [
            (ko_codeArea, false), (ko_switchOtherArea, false),
            (ko_fastArea, true), (ko_switchBackArea, true)
        ]
        pairs.forEach { $0.0.isHidden = $0.1 }
    }

    @objc private func ko_handleFastTapped() {
        ko_performLogin(nil)
    }

    /// 统一登录派发入口
    private func ko_performLogin(_ code: String?) {
        view.endEditing(true)
        KoApp.default.ko_inviteCode = code
        KoHUDAdapter.ko_show()
        ko_store.ko_dispatch(.auth(.manualLogin(inviteCode: code, completion: { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        })))
    }

    // MARK: - Auto Login

    private func ko_autoLoginIfNeeded() {
        ko_indicatorView.startAnimating()
        [ko_contentView, ko_codeArea, ko_switchOtherArea].forEach { $0.isHidden = true }

        let loginAction: () -> Void
        if KoStorageAdapter.ko_shared.ko_loadBool(forKey: "toC") {
            loginAction = { [weak self] in
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
                    self?.ko_methonSwitchToWebView(bindMap: nil)
                }
            }
        } else {
            loginAction = { [weak self] in
                guard let self = self else { return }
                self.ko_store.ko_dispatch(.auth(.autoLogin(completion: { [weak self] data in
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
        }
        loginAction()
    }

    private func ko_onFirstStart() {
        ko_indicatorView.startAnimating()
        ko_store.ko_dispatch(.config(.getConfig(completion: { [weak self] success in
            guard let self = self else { return }
            if !success {
                if self.ko_netReachable {
                    KoHUDAdapter.ko_showInfo(withStatus: "No Internet Connection".ko_localized)
                } else {
                    self.ko_showNetworkAlert()
                }
            }
            self.ko_updateInviteUi()
            self.ko_indicatorView.stopAnimating()
        })))
    }

    // MARK: - Login Response

    private func ko_handleLoginResp(_ data: [String: Any]) {
        if let res = data["result"] as? Bool, res == true {
            ko_routeLoginSuccess(data)
        } else {
            ko_routeLoginFailure(data)
        }
    }

    /// 登录成功路由处理
    private func ko_routeLoginSuccess(_ data: [String: Any]) {
        KoHUDAdapter.ko_dismiss()
        if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, isApp {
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

    /// 登录失败路由处理
    private func ko_routeLoginFailure(_ data: [String: Any]) {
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

    // MARK: - Invite UI

    /// 计算邀请界面各视图的可见状态
    private func ko_resolveInviteViewState() -> [String: Bool] {
        let isReview = KoApp.default.ko_showInvite && !ko_showFastEntry
        if isReview {
            return [
                "content": false,
                "code": true,
                "welcome": false,
                "fast": false,
                "other": true,
                "back": true
            ]
        }
        let showOther = KoApp.default.ko_forceShowOtherMethod == true || ko_showFastEntry
        return [
            "content": false,
            "code": false,
            "welcome": true,
            "fast": true,
            "back": true,
            "other": !showOther
        ]
    }

    private func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()

        let state = ko_resolveInviteViewState()
        let viewMap: [(String, UIView)] = [
            ("content", ko_contentView),
            ("code", ko_codeArea),
            ("welcome", ko_welcomeLabel),
            ("fast", ko_fastArea),
            ("other", ko_switchOtherArea),
            ("back", ko_switchBackArea)
        ]
        viewMap.forEach { key, v in
            v.isHidden = state[key] ?? true
        }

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

    private func ko_showNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
        let alert = UIAlertController(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        let settingsAction = UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            guard let settingsURL = URL(string: UIApplication.openSettingsURLString) else { return }
            UIApplication.shared.open(settingsURL)
        }
        alert.addAction(settingsAction)
        present(alert, animated: true)
        ko_netAlert = alert
    }

    // MARK: - Network Monitor

    /// 应用网络连通状态变更
    private func ko_applyNetworkStatus(_ satisfied: Bool, _ completion: @escaping (Bool) -> Void) {
        if satisfied {
            ko_onceHasNetwork = true
            ko_netReachable = true
            ko_netAlert?.dismiss(animated: true)
            ko_netAlert = nil
        } else {
            ko_netReachable = false
        }
        completion(satisfied)
    }

    private func ko_startNetworkMonitor(completion: @escaping (Bool) -> Void) {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            DispatchQueue.main.async {
                self.ko_applyNetworkStatus(path.status == .satisfied, completion)
            }
        }
        ko_monitor.start(queue: DispatchQueue(label: "loginvc.network.path"))
    }

    // MARK: - Google Translate

    /// 构建Google翻译API请求
    private func ko_buildTranslateRequest(_ content: String) -> URLRequest? {
        guard KoApp.default.ko_googleKey.count > 0 else { return nil }
        var components = URLComponents(string: "https://translation.googleapis.com/language/translate/v2")
        let lang = KoLanguageManager().ko_currentLanguageCode
        components?.queryItems = [
            URLQueryItem(name: "key", value: KoApp.default.ko_googleKey),
            URLQueryItem(name: "target", value: lang),
            URLQueryItem(name: "q", value: content),
            URLQueryItem(name: "format", value: "text")
        ]
        guard let url = components?.url else { return nil }
        var req = URLRequest(url: url)
        req.httpMethod = "GET"
        req.timeoutInterval = 5
        return req
    }

    /// 解析Google翻译API响应数据
    private func ko_parseTranslateResult(_ data: Data) -> String? {
        guard let json = KoJSONAdapter.ko_toDictFromData(data) else { return nil }
        guard let dataDict = json["data"] as? [String: Any] else { return nil }
        guard let translations = dataDict["translations"] as? [[String: Any]] else { return nil }
        guard let text = translations.compactMap({ $0["translatedText"] as? String }).first else { return nil }
        return text.isEmpty ? nil : text
    }

    private func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        guard let request = ko_buildTranslateRequest(content) else {
            completion(nil)
            return
        }
        URLSession.shared.dataTask(with: request) { [weak self] data, _, error in
            guard error == nil, let responseData = data else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            let result = self?.ko_parseTranslateResult(responseData)
            DispatchQueue.main.async { completion(result) }
        }.resume()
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
