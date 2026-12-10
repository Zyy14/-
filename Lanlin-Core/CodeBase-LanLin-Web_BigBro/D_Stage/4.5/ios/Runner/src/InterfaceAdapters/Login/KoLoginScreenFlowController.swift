//
//  KoLoginScreenFlowController.swift
//  Runner
//
//  登录界面流程编排：网络监测、自动/手动登录、邀请码 UI 状态与剪贴板，与 UIKit 视图通过 KoLoginScreenViewHandles 解耦。
//

import Foundation
import UIKit
import SVProgressHUD
import Network

/// 登录页子视图弱引用，由 `KoLoginViewController` 在布局完成后注入。
public class KoLoginScreenViewHandles: NSObject {
    public weak var ko_contentView: UIView?
    public weak var ko_codeArea: UIView?
    public weak var ko_codeTextField: UITextField?
    public weak var ko_indicatorView: UIActivityIndicatorView?
    public weak var ko_switchOtherArea: UIView?
    public weak var ko_welcomeLabel: UIView?
    public weak var ko_fastArea: UIView?
    public weak var ko_switchBackArea: UIView?
}

/// 视图显隐意图单元，描述单个视图的目标状态
private struct KoViewVisibilityIntent {
    let resolve: (KoLoginScreenViewHandles) -> UIView?
    let hidden: Bool
}

/// 登录壳层编排器：依赖六边形端口与 `KoLoginViewModel`，不构建具体控件约束。
public class KoLoginScreenFlowController: NSObject {

    private let ko_handles: KoLoginScreenViewHandles
    private let ko_loginPresentation: KoLoginPresentationDrivingPort
    private let ko_rootNavigate: KoRootWindowNavigatingPort
    private let ko_viewModel: KoLoginViewModel

    private weak var ko_presentingViewController: UIViewController?

    private let ko_monitor = NWPathMonitor()
    public var ko_hasCheckPasteboard = false
    public var ko_showFastEntry = false
    public var ko_netReachable = false
    public var ko_netAlert: UIAlertController?
    public var ko_handleFirstEnter = false
    public var ko_onceHasNetwork = false

    public init(
        viewHandles: KoLoginScreenViewHandles,
        loginPresentation: KoLoginPresentationDrivingPort,
        rootNavigate: KoRootWindowNavigatingPort,
        loginViewModel: KoLoginViewModel
    ) {
        self.ko_handles = viewHandles
        self.ko_loginPresentation = loginPresentation
        self.ko_rootNavigate = rootNavigate
        self.ko_viewModel = loginViewModel
        super.init()
    }

    public func ko_bindPresentingViewController(_ vc: UIViewController) {
        ko_presentingViewController = vc
    }

    // MARK: - Lifecycle hooks（由 VC 调用）

    public func ko_onViewDidLoad() {
        ko_showFastEntry = ko_loginPresentation.ko_hasHistoricalLoginKeychainEntry()
        ko_loginPresentation.ko_fetchRemoteAppConfig { _ in }

        ko_isNetworkAvailable { [weak self] _ in
            guard let self = self, !self.ko_handleFirstEnter else { return }
            self.ko_handleNetworkChangedOnLoad()
        }

        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in
            guard let self = self else { return }
            guard self.ko_handles.ko_contentView?.isHidden == true else { return }
            self.ko_handles.ko_indicatorView?.stopAnimating()
            self.ko_updateInviteUi()
        }
    }

    /// 网络状态变化时的加载阶段分发（状态转换驱动）
    private func ko_handleNetworkChangedOnLoad() {
        let transitions: [(condition: () -> Bool, action: () -> Void)] = [
            (
                { self.ko_netReachable && !self.ko_handleFirstEnter },
                {
                    self.ko_handleFirstEnter = true
                    self.ko_autoLoginIfNeeded()
                }
            ),
            (
                { !self.ko_netReachable && self.ko_onceHasNetwork },
                {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                        if !self.ko_netReachable { self.ko_showNetworkAlert() }
                    }
                }
            )
        ]
        for t in transitions where t.condition() {
            t.action()
            break
        }
    }

    public func ko_registerInviteAndLifecycleNotifications() {
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onInviteCode), name: Notification.Name(rawValue: "GetInviteCode"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    @objc private func ko_onInviteCode(_ n: Notification) {
        if let code = n.userInfo?["code"] as? String, code.count > 0 {
            ko_handles.ko_codeTextField?.text = code
        }
    }

    @objc private func ko_onBackground(_ n: Notification) {
        ko_hasCheckPasteboard = false
    }

    @objc private func ko_onForeground(_ n: Notification) {
        ko_checkPasteboard()
    }

    // MARK: - 剪贴板

    public func ko_checkPasteboard() {
        guard ko_isPasteboardCheckEligible() else { return }
        ko_hasCheckPasteboard = true
        ko_dispatchPasteboardContent()
    }

    /// 校验当前是否满足执行剪贴板检测的前提条件
    private func ko_isPasteboardCheckEligible() -> Bool {
        guard let view = ko_presentingViewController?.view, view.superview != nil else { return false }
        guard let codeArea = ko_handles.ko_codeArea,
              !codeArea.isHidden,
              !CGSizeEqualToSize(.zero, codeArea.bounds.size) else { return false }
        return !ko_hasCheckPasteboard
    }

    /// 根据剪贴板内容执行对应处理逻辑
    private func ko_dispatchPasteboardContent() {
        guard UIPasteboard.general.hasStrings else { return }
        let pasteString = UIPasteboard.general.string
        let isInviteCode = pasteString?.count == 6
        if isInviteCode {
            ko_handles.ko_codeTextField?.text = pasteString
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
                guard let self = self else { return }
                if self.ko_netReachable && !self.ko_loginPresentation.ko_hasHistoricalLoginKeychainEntry() {
                    self.ko_handleStartTapped()
                }
            }
        } else {
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
        }
    }

    // MARK: - 按钮动作

    public func ko_handleStartTapped() {
        guard let text = ko_handles.ko_codeTextField?.text, text.count > 0 else {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        ko_presentingViewController?.view.endEditing(true)
        ko_loginPresentation.ko_inviteCode = text
        SVProgressHUD.show()
        ko_viewModel.ko_performManualLogin(inviteCode: text) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }

    public func ko_handleNextTapped() {
        let intents: [KoViewVisibilityIntent] = [
            KoViewVisibilityIntent(resolve: { $0.ko_codeArea }, hidden: true),
            KoViewVisibilityIntent(resolve: { $0.ko_switchOtherArea }, hidden: true),
            KoViewVisibilityIntent(resolve: { $0.ko_welcomeLabel }, hidden: true),
            KoViewVisibilityIntent(resolve: { $0.ko_fastArea }, hidden: false),
            KoViewVisibilityIntent(resolve: { $0.ko_switchBackArea }, hidden: false),
        ]
        ko_applyVisibilityIntents(intents)
        ko_loginPresentation.ko_inviteCode = nil
    }

    public func ko_handleBackTapped() {
        let intents: [KoViewVisibilityIntent] = [
            KoViewVisibilityIntent(resolve: { $0.ko_codeArea }, hidden: false),
            KoViewVisibilityIntent(resolve: { $0.ko_switchOtherArea }, hidden: false),
            KoViewVisibilityIntent(resolve: { $0.ko_fastArea }, hidden: true),
            KoViewVisibilityIntent(resolve: { $0.ko_switchBackArea }, hidden: true),
        ]
        ko_applyVisibilityIntents(intents)
        ko_loginPresentation.ko_inviteCode = nil
    }

    public func ko_handleFastTapped() {
        ko_presentingViewController?.view.endEditing(true)
        ko_loginPresentation.ko_inviteCode = nil
        SVProgressHUD.show()
        ko_viewModel.ko_performManualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }

    /// 批量执行视图显隐意图
    private func ko_applyVisibilityIntents(_ intents: [KoViewVisibilityIntent]) {
        intents.forEach { intent in
            intent.resolve(ko_handles)?.isHidden = intent.hidden
        }
        ko_presentingViewController?.view.setNeedsLayout()
        ko_presentingViewController?.view.layoutIfNeeded()
        DispatchQueue.main.async { [weak self] in
            self?.ko_presentingViewController?.view.setNeedsLayout()
            self?.ko_presentingViewController?.view.layoutIfNeeded()
        }
    }

    // MARK: - 邀请码区域 UI

    public func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_handles.ko_indicatorView?.stopAnimating()

        let isReviewModeForNewUser = ko_loginPresentation.ko_showInvite && !ko_showFastEntry
        ko_applyInviteUiLayout(reviewMode: isReviewModeForNewUser)

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }
    }

    /// 根据模式应用邀请码区域显隐布局
    private func ko_applyInviteUiLayout(reviewMode: Bool) {
        let shouldShowOther = ko_loginPresentation.ko_forceShowOtherMethod == true || ko_showFastEntry
        let intents: [KoViewVisibilityIntent]
        if reviewMode {
            intents = [
                KoViewVisibilityIntent(resolve: { $0.ko_contentView }, hidden: false),
                KoViewVisibilityIntent(resolve: { $0.ko_codeArea }, hidden: true),
                KoViewVisibilityIntent(resolve: { $0.ko_welcomeLabel }, hidden: false),
                KoViewVisibilityIntent(resolve: { $0.ko_fastArea }, hidden: false),
                KoViewVisibilityIntent(resolve: { $0.ko_switchOtherArea }, hidden: true),
                KoViewVisibilityIntent(resolve: { $0.ko_switchBackArea }, hidden: true),
            ]
        } else {
            intents = [
                KoViewVisibilityIntent(resolve: { $0.ko_contentView }, hidden: false),
                KoViewVisibilityIntent(resolve: { $0.ko_codeArea }, hidden: false),
                KoViewVisibilityIntent(resolve: { $0.ko_welcomeLabel }, hidden: true),
                KoViewVisibilityIntent(resolve: { $0.ko_fastArea }, hidden: true),
                KoViewVisibilityIntent(resolve: { $0.ko_switchBackArea }, hidden: true),
                KoViewVisibilityIntent(resolve: { $0.ko_switchOtherArea }, hidden: !shouldShowOther),
            ]
        }
        ko_applyVisibilityIntents(intents)
    }

    // MARK: - 自动登录 / 首次配置

    public func ko_autoLoginIfNeeded() {
        ko_handles.ko_indicatorView?.startAnimating()
        ko_collapseLoginUiViews()

        let toCFlag = UserDefaults.standard.bool(forKey: "toC")
        if toCFlag {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
                self?.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
            }
        } else {
            ko_viewModel.ko_performAutoLogin { [weak self] data in
                guard let self = self else { return }
                self.ko_handles.ko_indicatorView?.stopAnimating()
                let succeeded = (data["result"] as? Bool) == true
                if !succeeded {
                    self.ko_loginPresentation.ko_clearStoredUserCredential()
                    self.ko_onFirstStart()
                }
                var mData = data
                mData["autoLogin"] = true
                self.ko_handleLoginResp(mData)
            }
        }
    }

    /// 收起登录区域视图（自动登录过渡期）
    private func ko_collapseLoginUiViews() {
        let targets: [(KoLoginScreenViewHandles) -> UIView?] = [
            { $0.ko_contentView },
            { $0.ko_codeArea },
            { $0.ko_switchOtherArea },
        ]
        targets.forEach { resolve in resolve(ko_handles)?.isHidden = true }
    }

    @objc public func ko_onFirstStart() {
        ko_handles.ko_indicatorView?.startAnimating()
        ko_loginPresentation.ko_fetchRemoteAppConfig { [weak self] success in
            guard let self = self else { return }
            if success {
                self.ko_updateInviteUi()
            } else {
                let msg = self.ko_netReachable ? "No Internet Connection".ko_localized : nil
                if let m = msg {
                    SVProgressHUD.showInfo(withStatus: m)
                } else {
                    self.ko_showNetworkAlert()
                }
            }
            self.ko_handles.ko_indicatorView?.stopAnimating()
        }
    }

    // MARK: - 登录结果

    public func ko_handleLoginResp(_ data: [String: Any]) {
        let succeeded = (data["result"] as? Bool) == true
        if succeeded {
            ko_handleLoginSuccess(data)
        } else {
            ko_handleLoginFailure(data)
        }
    }

    /// 登录成功路径处理
    private func ko_handleLoginSuccess(_ data: [String: Any]) {
        SVProgressHUD.dismiss()
        let isReviewPkg = (ko_loginPresentation.ko_strategy?["isReviewPkg"] as? Bool) == true
        if isReviewPkg {
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
            appDelegate.changeRootViewController()
        } else {
            UserDefaults.standard.removeObject(forKey: "toC")
            ko_rootNavigate.ko_switchToWebView(bindMap: nil)
            ko_loginPresentation.ko_persistLastLoginIdentifierAfterSuccess()
        }
        if let code = ko_loginPresentation.ko_inviteCode, code.count > 0 {
            ko_loginPresentation.ko_bindInviteCode(parameters: ["code": code]) { _ in }
        }
    }

    /// 登录失败路径处理，区分自动登录失败与手动登录失败
    private func ko_handleLoginFailure(_ data: [String: Any]) {
        ko_loginPresentation.ko_inviteCode = nil
        let isAutoLogin = (data["autoLogin"] as? Bool) == true
        if isAutoLogin {
            SVProgressHUD.dismiss()
            ko_checkPasteboard()
            return
        }
        guard ko_netReachable else {
            SVProgressHUD.dismiss()
            ko_showNetworkAlert()
            return
        }
        let rawMsg = data["msg"] as? String ?? ""
        guard rawMsg.count > 0 else {
            SVProgressHUD.dismiss()
            SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
            return
        }
        ko_viewModel.ko_googleTranslate(rawMsg) { [weak self] m in
            guard let self = self else { return }
            SVProgressHUD.dismiss()
            let shown = (m != nil && m!.count > 0) ? m! : rawMsg
            self.ko_showLoginMessage(shown)
        }
    }

    // MARK: - 弹窗

    private func ko_showLoginMessage(_ message: String) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        ko_presentingViewController?.present(alert, animated: true)
    }

    public func ko_showNetworkAlert() {
        ko_netAlert?.dismiss(animated: true)
        let alert = UIAlertController(title: "No Network Connection".ko_localized, message: "No network connection. Please check your internet settings.".ko_localized, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(settingsURL)
            }
        })
        ko_presentingViewController?.present(alert, animated: true)
        ko_netAlert = alert
    }

    // MARK: - 网络

    private func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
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
        ko_monitor.start(queue: DispatchQueue(label: "KoLoginScreenFlowController.path"))
    }
}
