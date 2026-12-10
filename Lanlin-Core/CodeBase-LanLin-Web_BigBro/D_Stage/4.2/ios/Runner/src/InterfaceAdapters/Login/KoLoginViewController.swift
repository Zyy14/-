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

    private lazy var ko_backgroundImageView: UIImageView = {
        let name = self.ko_loginPresentation.ko_launchBgName
        let iv = UIImageView(image: UIImage(named: name))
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

    public override func viewDidLoad() {
        super.viewDidLoad()
        let initSteps: [() -> Void] = [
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
            { [weak self] in self?.ko_flow.ko_onViewDidLoad() }
        ]
        initSteps.forEach { $0() }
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

    /// 将视图引用注入到 ViewHandles
    private func ko_wireViewHandles() {
        let h = ko_viewHandles
        h.ko_contentView = ko_contentView
        h.ko_codeArea = ko_codeArea
        h.ko_welcomeLabel = ko_welcomeLabel
        h.ko_fastArea = ko_fastArea
        h.ko_codeTextField = ko_codeTextField
        h.ko_indicatorView = ko_indicatorView
        h.ko_switchOtherArea = ko_switchOtherArea
        h.ko_switchBackArea = ko_switchBackArea
    }

    /// 订阅键盘弹出/收起通知
    private func ko_observeKeyboardNotifications() {
        let mapping: [(Notification.Name, Selector)] = [
            (UIResponder.keyboardWillShowNotification, #selector(ko_keyboardWillShow)),
            (UIResponder.keyboardWillHideNotification, #selector(ko_keyboardWillHide))
        ]
        mapping.forEach { NotificationCenter.default.addObserver(self, selector: $0.1, name: $0.0, object: nil) }
    }

    @objc private func ko_keyboardWillShow(_ notification: Notification) {
        guard let info = ko_extractKeyboardAnimationInfo(from: notification) else { return }
        UIView.animate(withDuration: info.duration) {
            self.view.transform = CGAffineTransform(translationX: 0, y: -info.keyboardHeight / 2)
        }
    }

    @objc private func ko_keyboardWillHide(_ notification: Notification) {
        guard let userInfo = notification.userInfo,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else { return }
        let target = self.view
        UIView.animate(withDuration: duration, animations: { target?.transform = .identity })
    }

    /// 从通知中解析键盘动画所需参数
    private func ko_extractKeyboardAnimationInfo(from notification: Notification) -> (keyboardHeight: CGFloat, duration: TimeInterval)? {
        guard let userInfo = notification.userInfo,
              let frame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return nil
        }
        return (frame.height, duration)
    }

    /// 构建视图树、约束布局并绑定交互事件
    private func ko_setupUI() {
        view.backgroundColor = .white
        ko_mountRootLayers()
        ko_mountCardContent()
        ko_mountFastModeContent()
        ko_bindButtonTargets()
        ko_applyInitialVisibility()
    }

    /// 挂载背景图和指示器到根视图
    private func ko_mountRootLayers() {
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

    /// 挂载邀请码输入区域及切换按钮到卡片
    private func ko_mountCardContent() {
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

    /// 挂载快速启动模式区域到卡片
    private func ko_mountFastModeContent() {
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

    /// 通过策略表批量绑定按钮点击事件
    private func ko_bindButtonTargets() {
        let bindings: [(UIControl, Selector)] = [
            (ko_startButton, #selector(ko_handleStartTapped)),
            (ko_switchOtherArea, #selector(ko_handleNextTapped)),
            (ko_fastArea, #selector(ko_handleFastTapped)),
            (ko_switchBackArea, #selector(ko_handleBackTapped))
        ]
        bindings.forEach { $0.0.addTarget(self, action: $0.1, for: .touchUpInside) }
    }

    /// 设置视图的初始隐藏状态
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
