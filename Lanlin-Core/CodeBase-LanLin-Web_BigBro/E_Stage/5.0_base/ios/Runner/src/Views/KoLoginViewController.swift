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

    private func ko_observeKeyboardNotifications() {
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillShow), name: UIResponder.keyboardWillShowNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillHide), name: UIResponder.keyboardWillHideNotification, object: nil)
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
        if ko_hasCheckPasteboard { return }
        ko_hasCheckPasteboard = true
        if UIPasteboard.general.hasStrings {
            if UIPasteboard.general.string?.count == 6 {
                ko_codeTextField.text = UIPasteboard.general.string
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
        view.endEditing(true)
        KoApp.default.ko_inviteCode = nil
        KoHUDAdapter.ko_show()
        ko_store.ko_dispatch(.auth(.manualLogin(inviteCode: nil, completion: { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        })))
    }

    // MARK: - Auto Login

    private func ko_autoLoginIfNeeded() {
        ko_indicatorView.startAnimating()
        if KoStorageAdapter.ko_shared.ko_loadBool(forKey: "toC") {
            ko_contentView.isHidden = true
            ko_codeArea.isHidden = true
            ko_switchOtherArea.isHidden = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
                self?.ko_methonSwitchToWebView(bindMap: nil)
            }
        } else {
            ko_contentView.isHidden = true
            ko_codeArea.isHidden = true
            ko_switchOtherArea.isHidden = true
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

    private func ko_handleLoginResp(_ data: [String: Any]) {
        if let res = data["result"] as? Bool, res == true {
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
        } else {
            KoApp.default.ko_inviteCode = nil
            if let autoLogin = data["autoLogin"] as? Bool, autoLogin {
                KoHUDAdapter.ko_dismiss()
                ko_checkPasteboard()
                return
            }
            if ko_netReachable {
                if let msg = data["msg"] as? String, msg.count > 0 {
                    ko_googleTranslate(msg) { [weak self] m in
                        guard let self = self else { return }
                        KoHUDAdapter.ko_dismiss()
                        let shown = (m != nil && m!.count > 0) ? m! : msg
                        self.ko_showLoginMessage(shown)
                    }
                } else {
                    KoHUDAdapter.ko_dismiss()
                    KoHUDAdapter.ko_showInfo(withStatus: "No Internet Connection".ko_localized)
                }
            } else {
                KoHUDAdapter.ko_dismiss()
                ko_showNetworkAlert()
            }
        }
    }

    // MARK: - Invite UI

    private func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_indicatorView.stopAnimating()
        ko_contentView.isHidden = false
        ko_codeArea.isHidden = false
        ko_fastArea.isHidden = true
        ko_switchOtherArea.isHidden = !(KoApp.default.ko_forceShowOtherMethod == true || ko_showFastEntry)

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }

        let isReviewModeForNewUser = KoApp.default.ko_showInvite && !ko_showFastEntry

        if isReviewModeForNewUser {
            ko_contentView.isHidden = false
            ko_codeArea.isHidden = true
            ko_welcomeLabel.isHidden = false
            ko_fastArea.isHidden = false
            ko_switchOtherArea.isHidden = true
            ko_switchBackArea.isHidden = true
        } else {
            ko_contentView.isHidden = false
            ko_codeArea.isHidden = false
            ko_welcomeLabel.isHidden = true
            ko_fastArea.isHidden = true
            ko_switchBackArea.isHidden = true
            let shouldShowOther = KoApp.default.ko_forceShowOtherMethod == true || ko_showFastEntry
            ko_switchOtherArea.isHidden = !shouldShowOther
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
        alert.addAction(UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(settingsURL)
            }
        })
        present(alert, animated: true)
        ko_netAlert = alert
    }

    // MARK: - Network Monitor

    private func ko_startNetworkMonitor(completion: @escaping (Bool) -> Void) {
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
        ko_monitor.start(queue: DispatchQueue(label: "loginvc.network.path"))
    }

    // MARK: - Google Translate

    private func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        if KoApp.default.ko_googleKey.count <= 0 {
            completion(nil)
            return
        }

        let targetLanguage = KoLanguageManager().ko_currentLanguageCode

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
                DispatchQueue.main.async { completion(nil) }
                return
            }

            guard let data = data else {
                DispatchQueue.main.async { completion(nil) }
                return
            }

            if let json = KoJSONAdapter.ko_toDictFromData(data),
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
                DispatchQueue.main.async { completion(nil) }
            }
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
