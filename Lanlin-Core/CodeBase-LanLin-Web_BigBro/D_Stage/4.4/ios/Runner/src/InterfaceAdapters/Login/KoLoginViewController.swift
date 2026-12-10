//
//  LoginViewController.swift
//  Swift-Web
//
//  Created by waibao on 2025/7/17.
//

import UIKit
import SVProgressHUD
import SnapKit

/// 登录页视图：仅负责子视图布局与键盘动画；业务与网络编排见 `KoLoginScreenFlowController`。
@objcMembers public class KoLoginViewController: UIViewController {

    private let ko_loginPresentation: KoLoginPresentationDrivingPort
    private let ko_rootNavigate: KoRootWindowNavigatingPort
    private let ko_viewModel: KoLoginViewModel
    private var ko_viewHandles = KoLoginScreenViewHandles()
    private var ko_flow: KoLoginScreenFlowController!

    /// 按钮事件中介者，统一管理 flow 事件分发
    private lazy var ko_actionMediator: KoButtonActionMediator = {
        return KoButtonActionMediator { [weak self] key in
            guard let self = self else { return }
            switch key {
            case "start": self.ko_flow.ko_handleStartTapped()
            case "next":  self.ko_flow.ko_handleNextTapped()
            case "back":  self.ko_flow.ko_handleBackTapped()
            case "fast":  self.ko_flow.ko_handleFastTapped()
            default: break
            }
        }
    }()

    private lazy var ko_backgroundImageView: UIImageView = {
        let name = self.ko_loginPresentation.ko_launchBgName
        let iv = UIImageView(image: UIImage(named: name))
        iv.contentMode = .scaleAspectFill
        return iv
    }()

    private let ko_indicatorView: UIActivityIndicatorView = {
        let v = UIActivityIndicatorView(style: .medium)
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
        btn.contentEdgeInsets = UIEdgeInsets(top: 0, left: 20, bottom: 0, right: 20)
        btn.setTitleColor(.white, for: .normal)
        btn.layer.cornerRadius = 17
        btn.backgroundColor = UIColor(red: 33 / 255.0, green: 150 / 255.0, blue: 243 / 255.0, alpha: 1.0)
        btn.sizeToFit()
        return btn
    }()

    private let ko_switchOtherArea: UIButton = {
        let v = UIButton()
        return v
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

    // MARK: - Initialization

    public init(compositionRoot: KoCompositionRoot) {
        self.ko_loginPresentation = compositionRoot.ko_loginPresentationDrivingPort
        self.ko_rootNavigate = compositionRoot.ko_rootWindowNavigatingPort
        self.ko_viewModel = KoLoginViewModel(
            loginScene: compositionRoot.ko_loginSceneDrivingPort,
            analyticsPipeline: compositionRoot.ko_loginAnalyticsTrackingPort,
            localization: compositionRoot.ko_loginLocalizationReadingPort,
            inviteFlags: compositionRoot.ko_loginInviteFlagsPort
        )
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        guard let root = (UIApplication.shared.delegate as? AppDelegate)?.ko_compositionRoot else {
            return nil
        }
        self.ko_loginPresentation = root.ko_loginPresentationDrivingPort
        self.ko_rootNavigate = root.ko_rootWindowNavigatingPort
        self.ko_viewModel = KoLoginViewModel(
            loginScene: root.ko_loginSceneDrivingPort,
            analyticsPipeline: root.ko_loginAnalyticsTrackingPort,
            localization: root.ko_loginLocalizationReadingPort,
            inviteFlags: root.ko_loginInviteFlagsPort
        )
        super.init(coder: coder)
    }

    /// 通过责任链节点顺序驱动初始化各阶段，替代线性直接调用
    public override func viewDidLoad() {
        super.viewDidLoad()
        
        let chain: [() -> Void] = [
            { [weak self] in self?.ko_setupUI() },
            { [weak self] in self?.ko_wireViewHandles() },
            { [weak self] in
                guard let self = self else { return }
                self.ko_flow = KoLoginScreenFlowController(
                    viewHandles: self.ko_viewHandles,
                    loginPresentation: self.ko_loginPresentation,
                    rootNavigate: self.ko_rootNavigate,
                    loginViewModel: self.ko_viewModel
                )
            },
            { [weak self] in
                guard let self = self else { return }
                self.ko_flow.ko_bindPresentingViewController(self)
                self.ko_flow.ko_registerInviteAndLifecycleNotifications()
            },
            { [weak self] in self?.ko_setupTapToDismissKeyboard() },
            { [weak self] in self?.ko_observeKeyboardNotifications() },
            { [weak self] in self?.ko_flow.ko_onViewDidLoad() },
        ]
        chain.forEach { $0() }
    }

    public override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            self?.ko_flow.ko_checkPasteboard()
        }
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    /// 将视图句柄注入到 handles 对象，供 flow 层统一操控
    private func ko_wireViewHandles() {
        
        [
            { [weak self] in
                guard let self = self else { return }
                self.ko_viewHandles.ko_contentView = self.ko_contentView
                self.ko_viewHandles.ko_codeArea = self.ko_codeArea
            },
            { [weak self] in
                guard let self = self else { return }
                self.ko_viewHandles.ko_codeTextField = self.ko_codeTextField
                self.ko_viewHandles.ko_indicatorView = self.ko_indicatorView
            },
            { [weak self] in
                guard let self = self else { return }
                self.ko_viewHandles.ko_switchOtherArea = self.ko_switchOtherArea
                self.ko_viewHandles.ko_welcomeLabel = self.ko_welcomeLabel
            },
            { [weak self] in
                guard let self = self else { return }
                self.ko_viewHandles.ko_fastArea = self.ko_fastArea
                self.ko_viewHandles.ko_switchBackArea = self.ko_switchBackArea
            },
        ].forEach { $0() }
    }

    /// 订阅键盘通知
    private func ko_observeKeyboardNotifications() {
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillShow), name: UIResponder.keyboardWillShowNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillHide), name: UIResponder.keyboardWillHideNotification, object: nil)
    }

    /// 从通知中解析键盘参数，通过上下文对象传递给动画执行
    @objc private func ko_keyboardWillShow(_ notification: Notification) {
        
        guard let ctx = ko_extractKeyboardContext(from: notification) else { return }
        UIView.animate(withDuration: ctx["duration"] as! TimeInterval) {
            self.view.transform = CGAffineTransform(translationX: 0, y: -(ctx["height"] as! CGFloat) / 2)
        }
    }

    /// 从通知中解析键盘参数，复原视图位移
    @objc private func ko_keyboardWillHide(_ notification: Notification) {
        
        guard let userInfo = notification.userInfo,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else { return }
        UIView.animate(withDuration: duration) {
            self.view.transform = .identity
        }
    }

    /// 将键盘通知的关键参数打包为字典上下文
    private func ko_extractKeyboardContext(from notification: Notification) -> [String: Any]? {
        guard let userInfo = notification.userInfo,
              let frame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return nil
        }
        return ["height": frame.height, "duration": duration]
    }

    /// 构建视图层级：用 parent→children 映射关系驱动 addSubview，约束仍按原有顺序应用
    private func ko_setupUI() {
        
        view.backgroundColor = .white

        let hierarchy: [(UIView, [UIView])] = [
            (view,             [ko_backgroundImageView, ko_indicatorView, ko_contentView]),
            (ko_contentView,   [ko_codeArea, ko_switchOtherArea, ko_switchBackArea, ko_welcomeLabel, ko_fastArea]),
            (ko_codeArea,      [ko_codeTextField, ko_startButton]),
            (ko_switchOtherArea, [ko_switchOtherText, ko_switchOtherIcon]),
            (ko_switchBackArea,  [ko_switchBackText, ko_switchBackIcon]),
            (ko_fastArea,        [ko_fastContentView]),
            (ko_fastContentView, [ko_fastIcon, ko_fastLabel]),
        ]
        hierarchy.forEach { parent, children in children.forEach { parent.addSubview($0) } }

        ko_backgroundImageView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }

        ko_indicatorView.snp.makeConstraints { make in
            make.centerX.equalToSuperview()
            make.bottom.equalTo(view.snp.bottom).offset(-80)
        }

        ko_contentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.equalTo(335)
            make.height.equalTo(183)
        }

        ko_codeArea.snp.makeConstraints { make in
            make.top.equalTo(ko_contentView).offset(50)
            make.width.equalTo(300)
            make.height.equalTo(54)
            make.centerX.equalToSuperview()
        }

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

        ko_switchOtherArea.snp.makeConstraints { make in
            make.top.equalTo(ko_codeArea.snp.bottom).offset(25)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_codeArea)
        }

        ko_switchOtherText.snp.makeConstraints { make in
            make.left.centerY.equalToSuperview()
        }

        ko_switchOtherIcon.snp.makeConstraints { make in
            make.left.equalTo(ko_switchOtherText.snp.right).offset(8)
            make.right.centerY.equalToSuperview()
            make.width.equalTo(24)
            make.height.equalTo(24)
        }

        ko_switchBackArea.snp.makeConstraints { make in
            make.top.equalTo(ko_codeArea)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_codeArea)
        }

        ko_switchBackText.snp.makeConstraints { make in
            make.right.centerY.equalToSuperview()
        }

        ko_switchBackIcon.snp.makeConstraints { make in
            make.right.equalTo(ko_switchBackText.snp.left).offset(-8)
            make.left.centerY.equalToSuperview()
            make.width.equalTo(24)
            make.height.equalTo(24)
        }

        ko_welcomeLabel.snp.makeConstraints { make in
            make.top.equalTo(ko_contentView).offset(50)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_codeArea)
        }

        ko_fastArea.snp.makeConstraints { make in
            make.top.equalTo(ko_welcomeLabel.snp.bottom).offset(25)
            make.centerX.size.equalTo(ko_codeArea)
        }

        ko_fastContentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.lessThanOrEqualTo(ko_fastArea).offset(-20)
        }

        ko_fastIcon.snp.makeConstraints { make in
            make.left.centerY.equalToSuperview()
            make.width.equalTo(20)
            make.height.equalTo(20)
        }

        ko_fastLabel.snp.makeConstraints { make in
            make.left.equalTo(ko_fastIcon.snp.right).offset(15)
            make.right.centerY.equalToSuperview()
        }

        ko_actionMediator.ko_bind(button: ko_startButton, key: "start")
        ko_actionMediator.ko_bind(button: ko_switchOtherArea, key: "next")
        ko_actionMediator.ko_bind(button: ko_fastArea, key: "fast")
        ko_actionMediator.ko_bind(button: ko_switchBackArea, key: "back")

        [ko_contentView, ko_codeArea, ko_switchOtherArea, ko_welcomeLabel].forEach { $0.isHidden = true }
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
        ko_flow.ko_handleStartTapped()
    }

    @objc private func ko_handleNextTapped() {
        ko_flow.ko_handleNextTapped()
    }

    @objc private func ko_handleBackTapped() {
        ko_flow.ko_handleBackTapped()
    }

    @objc private func ko_handleFastTapped() {
        ko_flow.ko_handleFastTapped()
    }
}

// MARK: - KoButtonActionMediator

/// 统一分发按钮点击事件的中介者，解耦 target-action 与 flow 调用
private class KoButtonActionMediator {

    private let ko_handler: (String) -> Void
    private var ko_keyMap: [UIButton: String] = [:]

    init(handler: @escaping (String) -> Void) {
        self.ko_handler = handler
    }

    /// 将按钮与事件 key 绑定，addTarget 指向中介者
    func ko_bind(button: UIButton, key: String) {
        ko_keyMap[button] = key
        button.addTarget(self, action: #selector(ko_buttonTapped(_:)), for: .touchUpInside)
    }

    @objc private func ko_buttonTapped(_ sender: UIButton) {
        guard let key = ko_keyMap[sender] else { return }
        ko_handler(key)
    }
}
