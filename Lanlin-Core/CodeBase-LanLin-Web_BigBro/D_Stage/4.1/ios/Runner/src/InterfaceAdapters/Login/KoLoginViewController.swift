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

    public override func viewDidLoad() {
        super.viewDidLoad()
        /* 原实现保留：
        ko_setupUI()
        ko_wireViewHandles()
        ko_flow = KoLoginScreenFlowController(...)
        ko_flow.ko_bindPresentingViewController(self)
        ko_flow.ko_registerInviteAndLifecycleNotifications()
        ko_setupTapToDismissKeyboard()
        ko_observeKeyboardNotifications()
        ko_flow.ko_onViewDidLoad()
        */
        let stages: [() -> Void] = [
            { [weak self] in self?.ko_setupUI() },
            { [weak self] in self?.ko_wireViewHandles() },
            { [weak self] in self?.ko_bootstrapFlowController() },
            { [weak self] in self?.ko_setupTapToDismissKeyboard() },
            { [weak self] in self?.ko_observeKeyboardNotifications() },
            { [weak self] in self?.ko_flow.ko_onViewDidLoad() }
        ]
        stages.forEach { $0() }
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

    /// 创建并初始化流程控制器
    private func ko_bootstrapFlowController() {
        ko_flow = KoLoginScreenFlowController(
            viewHandles: ko_viewHandles,
            loginPresentation: ko_loginPresentation,
            rootNavigate: ko_rootNavigate,
            loginViewModel: ko_viewModel
        )
        ko_flow.ko_bindPresentingViewController(self)
        ko_flow.ko_registerInviteAndLifecycleNotifications()
    }

    /// 将 UI 控件绑定到句柄容器
    private func ko_wireViewHandles() {
        /* 原实现保留：
        ko_viewHandles.ko_contentView = ko_contentView
        ko_viewHandles.ko_codeArea = ko_codeArea
        ko_viewHandles.ko_codeTextField = ko_codeTextField
        ko_viewHandles.ko_indicatorView = ko_indicatorView
        ko_viewHandles.ko_switchOtherArea = ko_switchOtherArea
        ko_viewHandles.ko_welcomeLabel = ko_welcomeLabel
        ko_viewHandles.ko_fastArea = ko_fastArea
        ko_viewHandles.ko_switchBackArea = ko_switchBackArea
        */
        let bindings: [(WritableKeyPath<KoLoginScreenViewHandles, UIView?>, UIView)] = [
            (\.ko_contentView, ko_contentView),
            (\.ko_codeArea, ko_codeArea),
            (\.ko_switchOtherArea, ko_switchOtherArea),
            (\.ko_welcomeLabel, ko_welcomeLabel),
            (\.ko_fastArea, ko_fastArea),
            (\.ko_switchBackArea, ko_switchBackArea)
        ]
        bindings.forEach { keyPath, view in ko_viewHandles[keyPath: keyPath] = view }
        ko_viewHandles.ko_codeTextField = ko_codeTextField
        ko_viewHandles.ko_indicatorView = ko_indicatorView
    }

    /// 注册键盘弹出/收起通知
    private func ko_observeKeyboardNotifications() {
        /* 原实现保留：
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillShow), name: UIResponder.keyboardWillShowNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_keyboardWillHide), name: UIResponder.keyboardWillHideNotification, object: nil)
        */
        let pairs: [(Notification.Name, Selector)] = [
            (UIResponder.keyboardWillShowNotification, #selector(ko_keyboardWillShow)),
            (UIResponder.keyboardWillHideNotification, #selector(ko_keyboardWillHide))
        ]
        pairs.forEach { name, sel in
            NotificationCenter.default.addObserver(self, selector: sel, name: name, object: nil)
        }
    }

    /// 从键盘通知中提取弹出动画参数（frame + duration）
    private func ko_extractKeyboardAnimationParams(_ notification: Notification) -> (height: CGFloat, duration: TimeInterval)? {
        guard let info = notification.userInfo,
              let frame = info[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let duration = info[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return nil
        }
        return (frame.height, duration)
    }

    /// 从键盘通知中仅提取动画时长
    private func ko_extractKeyboardHideDuration(_ notification: Notification) -> TimeInterval? {
        guard let info = notification.userInfo,
              let duration = info[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else {
            return nil
        }
        return duration
    }

    @objc private func ko_keyboardWillShow(_ notification: Notification) {
        /* 原实现保留：
        guard let userInfo = notification.userInfo,
              let keyboardFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else { return }
        let keyboardHeight = keyboardFrame.height
        UIView.animate(withDuration: duration) {
            self.view.transform = CGAffineTransform(translationX: 0, y: -keyboardHeight / 2)
        }
        */
        guard let params = ko_extractKeyboardAnimationParams(notification) else { return }
        UIView.animate(withDuration: params.duration) {
            self.view.transform = CGAffineTransform(translationX: 0, y: -params.height / 2)
        }
    }

    @objc private func ko_keyboardWillHide(_ notification: Notification) {
        /* 原实现保留：
        guard let userInfo = notification.userInfo,
              let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? TimeInterval else { return }
        UIView.animate(withDuration: duration) {
            self.view.transform = .identity
        }
        */
        guard let duration = ko_extractKeyboardHideDuration(notification) else { return }
        UIView.animate(withDuration: duration) {
            self.view.transform = .identity
        }
    }

    private func ko_setupUI() {
        /* 原实现保留：线性依次 addSubview + makeConstraints + addTarget + isHidden 设置 */
        view.backgroundColor = .white
        ko_installBackgroundLayer()
        ko_installContentCard()
        ko_installCodeInputZone()
        ko_installSwitchOtherZone()
        ko_installSwitchBackZone()
        ko_installFastLaunchZone()
        ko_bindButtonActions()
        ko_applyInitialVisibility()
    }

    /// 布局全屏背景图与加载指示器
    private func ko_installBackgroundLayer() {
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

    /// 布局白色内容卡片并放置邀请码输入行
    private func ko_installContentCard() {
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
    }

    /// 布局邀请码输入框与 Start 按钮
    private func ko_installCodeInputZone() {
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
    }

    /// 布局"Select Other"切换按钮行（文字 + 右箭头图标）
    private func ko_installSwitchOtherZone() {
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

    /// 布局"返回邀请码"切换按钮行（左箭头图标 + 文字）
    private func ko_installSwitchBackZone() {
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

    /// 布局欢迎文字与快速启动蓝色按钮
    private func ko_installFastLaunchZone() {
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

    /// 将四个按钮与对应事件处理器绑定
    private func ko_bindButtonActions() {
        let actionMap: [(UIControl, Selector)] = [
            (ko_startButton, #selector(ko_handleStartTapped)),
            (ko_switchOtherArea, #selector(ko_handleNextTapped)),
            (ko_fastArea, #selector(ko_handleFastTapped)),
            (ko_switchBackArea, #selector(ko_handleBackTapped))
        ]
        actionMap.forEach { control, selector in
            control.addTarget(self, action: selector, for: .touchUpInside)
        }
    }

    /// 设置内容区域各子视图的初始隐藏状态
    private func ko_applyInitialVisibility() {
        [ko_contentView, ko_codeArea, ko_switchOtherArea, ko_welcomeLabel].forEach {
            $0.isHidden = true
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
