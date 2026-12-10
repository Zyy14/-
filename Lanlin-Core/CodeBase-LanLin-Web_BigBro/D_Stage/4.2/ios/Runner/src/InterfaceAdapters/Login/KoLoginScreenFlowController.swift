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

/// UI 区域可见性配置上下文
private struct KoUiVisibilityContext {
    var contentHidden: Bool
    var codeAreaHidden: Bool
    var fastAreaHidden: Bool
    var welcomeLabelHidden: Bool
    var switchOtherHidden: Bool
    var switchBackHidden: Bool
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

        let networkReachableAction: () -> Void = { [weak self] in
            guard let self = self else { return }
            guard !self.ko_handleFirstEnter else { return }
            self.ko_handleFirstEnter = true
            self.ko_autoLoginIfNeeded()
        }
        let networkUnreachableAction: () -> Void = { [weak self] in
            guard let self = self else { return }
            guard self.ko_onceHasNetwork else { return }
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
                guard let self = self else { return }
                if !self.ko_netReachable { self.ko_showNetworkAlert() }
            }
        }
        ko_isNetworkAvailable { [weak self] _ in
            guard let self = self else { return }
            guard !self.ko_handleFirstEnter else { return }
            if self.ko_netReachable {
                networkReachableAction()
            } else {
                networkUnreachableAction()
            }
        }

        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in
            guard let self = self else { return }
            if self.ko_handles.ko_contentView?.isHidden == true {
                self.ko_handles.ko_indicatorView?.stopAnimating()
                self.ko_updateInviteUi()
            }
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
        let viewReady: Bool = {
            guard let v = ko_presentingViewController?.view else { return false }
            return v.superview != nil
        }()
        let codeAreaVisible: Bool = {
            guard let area = ko_handles.ko_codeArea else { return false }
            return !area.isHidden && !CGSizeEqualToSize(.zero, area.bounds.size)
        }()
        guard viewReady, codeAreaVisible, !ko_hasCheckPasteboard else { return }
        ko_hasCheckPasteboard = true
        guard UIPasteboard.general.hasStrings else { return }

        let pasteboardContent = UIPasteboard.general.string
        let isValidCode = pasteboardContent?.count == 6
        let hudMessage = isValidCode
            ? "The content of the clipboard has been filled in.".ko_localized
            : "The content of the clipboard is not an invitation code.".ko_localized

        if isValidCode {
            ko_handles.ko_codeTextField?.text = pasteboardContent
        }
        SVProgressHUD.showInfo(withStatus: hudMessage)

        guard isValidCode else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self = self else { return }
            if self.ko_netReachable && !self.ko_loginPresentation.ko_hasHistoricalLoginKeychainEntry() {
                self.ko_handleStartTapped()
            }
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
        let targets: [(UIView?, Bool)] = [
            (ko_handles.ko_codeArea, true),
            (ko_handles.ko_switchOtherArea, true),
            (ko_handles.ko_welcomeLabel, true),
            (ko_handles.ko_fastArea, false),
            (ko_handles.ko_switchBackArea, false)
        ]
        targets.forEach { view, hidden in view?.isHidden = hidden }
        ko_loginPresentation.ko_inviteCode = nil
    }

    public func ko_handleBackTapped() {
        let targets: [(UIView?, Bool)] = [
            (ko_handles.ko_codeArea, false),
            (ko_handles.ko_switchOtherArea, false),
            (ko_handles.ko_fastArea, true),
            (ko_handles.ko_switchBackArea, true)
        ]
        targets.forEach { view, hidden in view?.isHidden = hidden }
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

    // MARK: - 邀请码区域 UI

    /// 将 UI 可见性上下文应用到 handles
    private func ko_applyUiVisibility(_ ctx: KoUiVisibilityContext) {
        ko_handles.ko_contentView?.isHidden = ctx.contentHidden
        ko_handles.ko_codeArea?.isHidden = ctx.codeAreaHidden
        ko_handles.ko_fastArea?.isHidden = ctx.fastAreaHidden
        ko_handles.ko_welcomeLabel?.isHidden = ctx.welcomeLabelHidden
        ko_handles.ko_switchOtherArea?.isHidden = ctx.switchOtherHidden
        ko_handles.ko_switchBackArea?.isHidden = ctx.switchBackHidden
        ko_presentingViewController?.view.setNeedsLayout()
        ko_presentingViewController?.view.layoutIfNeeded()
    }

    public func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_handles.ko_indicatorView?.stopAnimating()

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }

        let isReviewModeForNewUser = ko_loginPresentation.ko_showInvite && !ko_showFastEntry
        let shouldShowOther = ko_loginPresentation.ko_forceShowOtherMethod == true || ko_showFastEntry

        let ctx: KoUiVisibilityContext = isReviewModeForNewUser
            ? KoUiVisibilityContext(
                contentHidden: false,
                codeAreaHidden: true,
                fastAreaHidden: false,
                welcomeLabelHidden: false,
                switchOtherHidden: true,
                switchBackHidden: true
            )
            : KoUiVisibilityContext(
                contentHidden: false,
                codeAreaHidden: false,
                fastAreaHidden: true,
                welcomeLabelHidden: true,
                switchOtherHidden: !shouldShowOther,
                switchBackHidden: true
            )

        ko_applyUiVisibility(ctx)
    }

    // MARK: - 自动登录 / 首次配置

    public func ko_autoLoginIfNeeded() {
        ko_handles.ko_indicatorView?.startAnimating()

        let hideAll: () -> Void = { [weak self] in
            guard let self = self else { return }
            self.ko_handles.ko_contentView?.isHidden = true
            self.ko_handles.ko_codeArea?.isHidden = true
            self.ko_handles.ko_switchOtherArea?.isHidden = true
        }
        hideAll()

        let isToCUser = UserDefaults.standard.bool(forKey: "toC")
        if isToCUser {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
                self?.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
            }
            return
        }

        ko_viewModel.ko_performAutoLogin { [weak self] data in
            guard let self = self else { return }
            self.ko_handles.ko_indicatorView?.stopAnimating()
            let loginSucceeded = (data["result"] as? Bool) == true
            if !loginSucceeded {
                self.ko_loginPresentation.ko_clearStoredUserCredential()
                self.ko_onFirstStart()
            }
            var mData = data
            mData["autoLogin"] = true
            self.ko_handleLoginResp(mData)
        }
    }

    @objc public func ko_onFirstStart() {
        ko_handles.ko_indicatorView?.startAnimating()
        ko_loginPresentation.ko_fetchRemoteAppConfig { [weak self] success in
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
            self.ko_handles.ko_indicatorView?.stopAnimating()
        }
    }

    // MARK: - 登录结果

    public func ko_handleLoginResp(_ data: [String: Any]) {
        let loginSucceeded = (data["result"] as? Bool) == true
        if loginSucceeded {
            ko_handleLoginSuccess(data)
        } else {
            ko_handleLoginFailure(data)
        }
    }

    /// 登录成功路由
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

    /// 登录失败路由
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
        let msg = data["msg"] as? String ?? ""
        guard msg.count > 0 else {
            SVProgressHUD.dismiss()
            SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
            return
        }
        ko_viewModel.ko_googleTranslate(msg) { [weak self] m in
            guard let self = self else { return }
            SVProgressHUD.dismiss()
            let shown = (m != nil && m!.count > 0) ? m! : msg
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
        let alert = UIAlertController(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            preferredStyle: .alert
        )
        let actions: [(String, UIAlertAction.Style, (() -> Void)?)] = [
            ("Cancel".ko_localized, .cancel, nil),
            ("Open Settings".ko_localized, .default, {
                if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                    UIApplication.shared.open(settingsURL)
                }
            })
        ]
        actions.forEach { title, style, handler in
            alert.addAction(UIAlertAction(title: title, style: style) { _ in handler?() })
        }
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
