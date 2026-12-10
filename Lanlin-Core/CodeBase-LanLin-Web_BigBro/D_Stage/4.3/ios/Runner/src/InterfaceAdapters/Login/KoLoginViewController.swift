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
    private let ko_viewHandles = KoLoginScreenViewHandles()
    private var ko_flow: KoLoginScreenFlowController!

    /// A2：按钮标识符 → FlowController 动作的分发表
    private lazy var ko_actionDispatchTable: [String: () -> Void] = [
        "start": { [weak self] in self?.ko_flow.ko_handleStartTapped() },
        "next":  { [weak self] in self?.ko_flow.ko_handleNextTapped() },
        "back":  { [weak self] in self?.ko_flow.ko_handleBackTapped() },
        "fast":  { [weak self] in self?.ko_flow.ko_handleFastTapped() },
    ]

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

    /// A1：按初始化阶段顺序依次推进，视图→句柄→控制器→交互→业务
    public override func viewDidLoad() {
        super.viewDidLoad()
        let phases: [() -> Void] = [
            { self.ko_setupUI() },
            { self.ko_wireViewHandles() },
            {
                self.ko_flow = KoLoginScreenFlowController(
                    viewHandles: self.ko_viewHandles,
                    loginPresentation: self.ko_loginPresentation,
                    rootNavigate: self.ko_rootNavigate,
                    loginViewModel: self.ko_viewModel
                )
                self.ko_flow.ko_bindPresentingViewController(self)
                self.ko_flow.ko_registerInviteAndLifecycleNotifications()
            },
            { self.ko_setupTapToDismissKeyboard() },
            { self.ko_observeKeyboardNotifications() },
            { self.ko_flow.ko_onViewDidLoad() },
        ]
        phases.forEach { $0() }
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

    /// B1：通过闭包管道将视图引用注入句柄对象
    private func ko_wireViewHandles() {
        let bindings: [(KoLoginScreenViewHandles) -> Void] = [
            { $0.ko_contentView    = self.ko_contentView },
            { $0.ko_codeArea       = self.ko_codeArea },
            { $0.ko_welcomeLabel   = self.ko_welcomeLabel },
            { $0.ko_fastArea       = self.ko_fastArea },
            { $0.ko_switchOtherArea = self.ko_switchOtherArea },
            { $0.ko_switchBackArea = self.ko_switchBackArea },
            { $0.ko_codeTextField  = self.ko_codeTextField },
            { $0.ko_indicatorView  = self.ko_indicatorView },
        ]
        bindings.forEach { $0(ko_viewHandles) }
    }

    /// A2：通知名称 → 处理闭包的分发注册表
    private func ko_observeKeyboardNotifications() {
        let registry: [(Notification.Name, Selector)] = [
            (UIResponder.keyboardWillShowNotification, #selector(ko_keyboardWillShow)),
            (UIResponder.keyboardWillHideNotification, #selector(ko_keyboardWillHide)),
        ]
        registry.forEach { NotificationCenter.default.addObserver(self, selector: $0.1, name: $0.0, object: nil) }
    }

    /// D1：从通知中解析键盘动画参数，返回 (height, duration)；解析失败返回 nil
    private func ko_extractKeyboardParams(from notification: Notification) -> (height: CGFloat, duration: TimeInterval)? {
        guard let info = notification.userInfo,
              let frame = info[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let duration = info[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return nil
        }
        return (frame.height, duration)
    }

    @objc private func ko_keyboardWillShow(_ notification: Notification) {
        guard let params = ko_extractKeyboardParams(from: notification) else { return }
        UIView.animate(withDuration: params.duration) {
            self.view.transform = CGAffineTransform(translationX: 0, y: -params.height / 2)
        }
    }

    @objc private func ko_keyboardWillHide(_ notification: Notification) {
        guard let userInfo = notification.userInfo,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else { return }
        UIView.animate(withDuration: duration) {
            self.view.transform = .identity
        }
    }

    /// E3：按视图层级拆分为语义化构建段，A1 重组：背景层→卡片层→交互注册→初始隐藏
    private func ko_setupUI() {
        view.backgroundColor = .white
        ko_mountBackgroundLayer()
        ko_mountCardLayer()
        ko_registerButtonActions()
        ko_applyInitialVisibility()
    }

    /// 背景层：全屏背景图 + 加载指示器
    private func ko_mountBackgroundLayer() {
        view.addSubview(ko_backgroundImageView)
        ko_backgroundImageView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        view.addSubview(ko_indicatorView)
        ko_indicatorView.snp.makeConstraints { make in
            make.centerX.equalToSuperview()
            make.bottom.equalTo(view.snp.bottom).offset(-80)
        }
    }

    /// 卡片层：白色内容卡及其内部所有子视图
    private func ko_mountCardLayer() {
        view.addSubview(ko_contentView)
        ko_contentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.equalTo(335)
            make.height.equalTo(183)
        }
        ko_mountInviteCodePanel()
        ko_mountFastStartPanel()
    }

    /// 邀请码面板：输入框区 + 切换按钮区（含返回区）
    private func ko_mountInviteCodePanel() {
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
    }

    /// 快速启动面板：欢迎语 + 蓝色快速启动按钮
    private func ko_mountFastStartPanel() {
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

    /// A2：通过分发表将按钮与对应动作绑定，避免逐一注册 target-action
    private func ko_registerButtonActions() {
        let buttonMap: [(UIControl, String)] = [
            (ko_startButton,      "start"),
            (ko_switchOtherArea,  "next"),
            (ko_fastArea,         "fast"),
            (ko_switchBackArea,   "back"),
        ]
        buttonMap.forEach { control, key in
            control.addTarget(self, action: #selector(ko_dispatchButtonAction(_:)), for: .touchUpInside)
            control.accessibilityIdentifier = key
        }
    }

    /// 初始隐藏状态：内容卡、输入区、切换区、欢迎文本默认不可见
    private func ko_applyInitialVisibility() {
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

    /// A2：统一分发入口，根据 accessibilityIdentifier 查表执行对应 FlowController 动作
    @objc private func ko_dispatchButtonAction(_ sender: UIControl) {
        guard let key = sender.accessibilityIdentifier,
              let action = ko_actionDispatchTable[key] else { return }
        action()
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
