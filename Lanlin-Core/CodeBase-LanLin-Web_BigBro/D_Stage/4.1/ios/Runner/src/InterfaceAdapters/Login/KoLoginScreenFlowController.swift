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
        /* 原实现保留：
        if ko_loginPresentation.ko_hasHistoricalLoginKeychainEntry() {
            ko_showFastEntry = true
        }
        ko_loginPresentation.ko_fetchRemoteAppConfig { _ in }
        ko_isNetworkAvailable { [weak self] _ in
            guard let self = self else { return }
            guard !self.ko_handleFirstEnter else { return }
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
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in
            guard let self = self else { return }
            if self.ko_handles.ko_contentView?.isHidden == true {
                self.ko_handles.ko_indicatorView?.stopAnimating()
                self.ko_updateInviteUi()
            }
        }
        */
        if ko_loginPresentation.ko_hasHistoricalLoginKeychainEntry() {
            ko_showFastEntry = true
        }
        ko_loginPresentation.ko_fetchRemoteAppConfig { _ in }
        ko_isNetworkAvailable { [weak self] _ in
            self?.ko_handleNetworkChange()
        }
        ko_fallbackAfterTimeout()
    }

    /// 网络状态变化时的首次进入决策
    private func ko_handleNetworkChange() {
        guard !ko_handleFirstEnter else { return }
        let steps: [(condition: Bool, action: () -> Void)] = [
            (ko_netReachable, { [weak self] in
                guard let self = self, !self.ko_handleFirstEnter else { return }
                self.ko_handleFirstEnter = true
                self.ko_autoLoginIfNeeded()
            }),
            (!ko_netReachable && ko_onceHasNetwork, { [weak self] in
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                    guard let self = self else { return }
                    if !self.ko_netReachable {
                        self.ko_showNetworkAlert()
                    }
                }
            })
        ]
        steps.first(where: { $0.condition })?.action()
    }

    /// 10秒兜底：若内容区仍隐藏则强制展示邀请码UI
    private func ko_fallbackAfterTimeout() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in
            guard let self = self else { return }
            if self.ko_handles.ko_contentView?.isHidden == true {
                self.ko_handles.ko_indicatorView?.stopAnimating()
                self.ko_updateInviteUi()
            }
        }
    }

    public func ko_registerInviteAndLifecycleNotifications() {
        /* 原实现保留：
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onInviteCode), name: Notification.Name(rawValue: "GetInviteCode"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(ko_onForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
        */
        let notificationPairs: [(Notification.Name, Selector)] = [
            (Notification.Name(rawValue: "GetInviteCode"), #selector(ko_onInviteCode)),
            (UIApplication.didEnterBackgroundNotification, #selector(ko_onBackground)),
            (UIApplication.willEnterForegroundNotification, #selector(ko_onForeground))
        ]
        notificationPairs.forEach {
            NotificationCenter.default.addObserver(self, selector: $0.1, name: $0.0, object: nil)
        }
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
        /* 原实现保留：
        guard let view = ko_presentingViewController?.view, view.superview != nil else { return }
        guard let codeArea = ko_handles.ko_codeArea, !codeArea.isHidden, !CGSizeEqualToSize(.zero, codeArea.bounds.size) else { return }
        if ko_hasCheckPasteboard { return }
        ko_hasCheckPasteboard = true
        if UIPasteboard.general.hasStrings {
            if UIPasteboard.general.string?.count == 6 {
                ko_handles.ko_codeTextField?.text = UIPasteboard.general.string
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
        */
        guard ko_isPasteboardCheckReady() else { return }
        ko_hasCheckPasteboard = true
        guard UIPasteboard.general.hasStrings else { return }
        ko_dispatchPasteboardContent(UIPasteboard.general.string)
    }

    /// 验证当前是否满足剪贴板检查前置条件
    private func ko_isPasteboardCheckReady() -> Bool {
        guard let view = ko_presentingViewController?.view, view.superview != nil else { return false }
        guard let codeArea = ko_handles.ko_codeArea, !codeArea.isHidden,
              !CGSizeEqualToSize(.zero, codeArea.bounds.size) else { return false }
        return !ko_hasCheckPasteboard
    }

    /// 根据剪贴板内容长度分发处理策略
    private func ko_dispatchPasteboardContent(_ content: String?) {
        if content?.count == 6 {
            ko_handles.ko_codeTextField?.text = content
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
        /* 原实现保留：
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
        */
        let validatedCode = ko_handles.ko_codeTextField?.text.flatMap { $0.count > 0 ? $0 : nil }
        guard let code = validatedCode else {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        ko_presentingViewController?.view.endEditing(true)
        ko_loginPresentation.ko_inviteCode = code
        SVProgressHUD.show()
        ko_submitManualLogin(inviteCode: code)
    }

    public func ko_handleNextTapped() {
        /* 原实现保留：
        ko_handles.ko_codeArea?.isHidden = true
        ko_handles.ko_switchOtherArea?.isHidden = true
        ko_handles.ko_welcomeLabel?.isHidden = true
        ko_handles.ko_fastArea?.isHidden = false
        ko_handles.ko_switchBackArea?.isHidden = false
        ko_loginPresentation.ko_inviteCode = nil
        */
        let pairs: [(UIView?, Bool)] = [
            (ko_handles.ko_codeArea, true),
            (ko_handles.ko_switchOtherArea, true),
            (ko_handles.ko_welcomeLabel, true),
            (ko_handles.ko_fastArea, false),
            (ko_handles.ko_switchBackArea, false)
        ]
        pairs.forEach { $0.0?.isHidden = $0.1 }
        ko_loginPresentation.ko_inviteCode = nil
    }

    public func ko_handleBackTapped() {
        /* 原实现保留：
        ko_handles.ko_codeArea?.isHidden = false
        ko_handles.ko_switchOtherArea?.isHidden = false
        ko_handles.ko_fastArea?.isHidden = true
        ko_handles.ko_switchBackArea?.isHidden = true
        ko_loginPresentation.ko_inviteCode = nil
        */
        let pairs: [(UIView?, Bool)] = [
            (ko_handles.ko_codeArea, false),
            (ko_handles.ko_switchOtherArea, false),
            (ko_handles.ko_fastArea, true),
            (ko_handles.ko_switchBackArea, true)
        ]
        pairs.forEach { $0.0?.isHidden = $0.1 }
        ko_loginPresentation.ko_inviteCode = nil
    }

    public func ko_handleFastTapped() {
        /* 原实现保留：
        ko_presentingViewController?.view.endEditing(true)
        ko_loginPresentation.ko_inviteCode = nil
        SVProgressHUD.show()
        ko_viewModel.ko_performManualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
        */
        ko_presentingViewController?.view.endEditing(true)
        ko_loginPresentation.ko_inviteCode = nil
        SVProgressHUD.show()
        ko_submitManualLogin(inviteCode: nil)
    }

    /// 统一执行手动登录请求并转发结果
    private func ko_submitManualLogin(inviteCode: String?) {
        ko_viewModel.ko_performManualLogin(inviteCode: inviteCode) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }

    // MARK: - 邀请码区域 UI

    public func ko_updateInviteUi() {
        /* 原实现保留：
        ko_handleFirstEnter = true
        ko_handles.ko_indicatorView?.stopAnimating()
        ko_handles.ko_contentView?.isHidden = false
        ko_handles.ko_codeArea?.isHidden = false
        ko_handles.ko_fastArea?.isHidden = true
        ko_handles.ko_switchOtherArea?.isHidden = !(ko_loginPresentation.ko_forceShowOtherMethod == true || ko_showFastEntry)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }
        let isReviewModeForNewUser = ko_loginPresentation.ko_showInvite && !ko_showFastEntry
        if isReviewModeForNewUser {
            ko_handles.ko_contentView?.isHidden = false
            ko_handles.ko_codeArea?.isHidden = true
            ko_handles.ko_welcomeLabel?.isHidden = false
            ko_handles.ko_fastArea?.isHidden = false
            ko_handles.ko_switchOtherArea?.isHidden = true
            ko_handles.ko_switchBackArea?.isHidden = true
        } else {
            ko_handles.ko_contentView?.isHidden = false
            ko_handles.ko_codeArea?.isHidden = false
            ko_handles.ko_welcomeLabel?.isHidden = true
            ko_handles.ko_fastArea?.isHidden = true
            ko_handles.ko_switchBackArea?.isHidden = true
            let shouldShowOther = ko_loginPresentation.ko_forceShowOtherMethod == true || ko_showFastEntry
            ko_handles.ko_switchOtherArea?.isHidden = !shouldShowOther
        }
        */
        ko_handleFirstEnter = true
        ko_handles.ko_indicatorView?.stopAnimating()
        ko_applyInviteUiLayout()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }
    }

    /// 根据审核模式/普通模式配置各子视图可见性
    private func ko_applyInviteUiLayout() {
        let isReviewMode = ko_loginPresentation.ko_showInvite && !ko_showFastEntry
        let shouldShowOther = ko_loginPresentation.ko_forceShowOtherMethod == true || ko_showFastEntry

        let reviewConfig: [(UIView?, Bool)] = [
            (ko_handles.ko_contentView, false),
            (ko_handles.ko_codeArea, true),
            (ko_handles.ko_welcomeLabel, false),
            (ko_handles.ko_fastArea, false),
            (ko_handles.ko_switchOtherArea, true),
            (ko_handles.ko_switchBackArea, true)
        ]
        let normalConfig: [(UIView?, Bool)] = [
            (ko_handles.ko_contentView, false),
            (ko_handles.ko_codeArea, false),
            (ko_handles.ko_welcomeLabel, true),
            (ko_handles.ko_fastArea, true),
            (ko_handles.ko_switchBackArea, true),
            (ko_handles.ko_switchOtherArea, !shouldShowOther)
        ]
        let config = isReviewMode ? reviewConfig : normalConfig
        config.forEach { $0.0?.isHidden = $0.1 }
        ko_presentingViewController?.view.setNeedsLayout()
        ko_presentingViewController?.view.layoutIfNeeded()
    }

    // MARK: - 自动登录 / 首次配置

    public func ko_autoLoginIfNeeded() {
        /* 原实现保留：
        ko_handles.ko_indicatorView?.startAnimating()
        if UserDefaults.standard.bool(forKey: "toC") {
            ko_handles.ko_contentView?.isHidden = true
            ko_handles.ko_codeArea?.isHidden = true
            ko_handles.ko_switchOtherArea?.isHidden = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
                self?.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
            }
        } else {
            ko_handles.ko_contentView?.isHidden = true
            ko_handles.ko_codeArea?.isHidden = true
            ko_handles.ko_switchOtherArea?.isHidden = true
            ko_viewModel.ko_performAutoLogin { [weak self] data in
                guard let self = self else { return }
                self.ko_handles.ko_indicatorView?.stopAnimating()
                if let res = data["result"] as? Bool, res == true {
                } else {
                    self.ko_loginPresentation.ko_clearStoredUserCredential()
                    self.ko_onFirstStart()
                }
                var mData = data
                mData["autoLogin"] = true
                self.ko_handleLoginResp(mData)
            }
        }
        */
        ko_handles.ko_indicatorView?.startAnimating()
        [ko_handles.ko_contentView, ko_handles.ko_codeArea, ko_handles.ko_switchOtherArea].forEach {
            $0?.isHidden = true
        }
        let isToCMode = UserDefaults.standard.bool(forKey: "toC")
        if isToCMode {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
                self?.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
            }
        } else {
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
    }

    @objc public func ko_onFirstStart() {
        /* 原实现保留：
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
        */
        ko_handles.ko_indicatorView?.startAnimating()
        ko_loginPresentation.ko_fetchRemoteAppConfig { [weak self] success in
            guard let self = self else { return }
            defer { self.ko_handles.ko_indicatorView?.stopAnimating() }
            guard success else {
                self.ko_netReachable
                    ? SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
                    : self.ko_showNetworkAlert()
                return
            }
            self.ko_updateInviteUi()
        }
    }

    // MARK: - 登录结果

    public func ko_handleLoginResp(_ data: [String: Any]) {
        /* 原实现保留：
        if let res = data["result"] as? Bool, res == true {
            SVProgressHUD.dismiss()
            if let isApp = ko_loginPresentation.ko_strategy?["isReviewPkg"] as? Bool, isApp {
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
        } else {
            ko_loginPresentation.ko_inviteCode = nil
            if let autoLogin = data["autoLogin"] as? Bool, autoLogin {
                SVProgressHUD.dismiss()
                ko_checkPasteboard()
                return
            }
            if ko_netReachable {
                if let msg = data["msg"] as? String, msg.count > 0 {
                    ko_viewModel.ko_googleTranslate(msg) { [weak self] m in
                        guard let self = self else { return }
                        SVProgressHUD.dismiss()
                        let shown = (m != nil && m!.count > 0) ? m! : msg
                        self.ko_showLoginMessage(shown)
                    }
                } else {
                    SVProgressHUD.dismiss()
                    SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
                }
            } else {
                SVProgressHUD.dismiss()
                ko_showNetworkAlert()
            }
        }
        */
        let succeeded = (data["result"] as? Bool) == true
        if succeeded {
            ko_handleLoginSuccess(data)
        } else {
            ko_handleLoginFailure(data)
        }
    }

    /// 登录成功分支处理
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

    /// 登录失败分支处理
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
        let msg = (data["msg"] as? String).flatMap { $0.count > 0 ? $0 : nil }
        guard let errorMsg = msg else {
            SVProgressHUD.dismiss()
            SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized)
            return
        }
        ko_viewModel.ko_googleTranslate(errorMsg) { [weak self] translated in
            guard let self = self else { return }
            SVProgressHUD.dismiss()
            let shown = (translated != nil && translated!.count > 0) ? translated! : errorMsg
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
        /* 原实现保留：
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
        */
        ko_netAlert?.dismiss(animated: true)
        let alert = ko_buildNetworkAlert()
        ko_presentingViewController?.present(alert, animated: true)
        ko_netAlert = alert
    }

    /// 构建无网络提示弹窗
    private func ko_buildNetworkAlert() -> UIAlertController {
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
        return alert
    }

    // MARK: - 网络

    private func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        /* 原实现保留：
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
        */
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            let reachable = path.status == .satisfied
            DispatchQueue.main.async {
                self.ko_applyNetworkState(reachable: reachable, completion: completion)
            }
        }
        ko_monitor.start(queue: DispatchQueue(label: "KoLoginScreenFlowController.path"))
    }

    /// 应用网络状态并分发回调
    private func ko_applyNetworkState(reachable: Bool, completion: (Bool) -> Void) {
        ko_netReachable = reachable
        if reachable {
            ko_onceHasNetwork = true
            ko_netAlert?.dismiss(animated: true)
            ko_netAlert = nil
        }
        completion(reachable)
    }
}
