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

/// 视图显隐配置表，声明式描述一次 UI 状态切换
private struct KoViewVisibilityMap {
    let contentHidden: Bool
    let codeAreaHidden: Bool
    let fastAreaHidden: Bool
    let switchOtherHidden: Bool
    let welcomeHidden: Bool
    let switchBackHidden: Bool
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
            self?.ko_dispatchNetworkEvent()
        }

        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in
            guard let self = self else { return }
            if self.ko_handles.ko_contentView?.isHidden == true {
                self.ko_handles.ko_indicatorView?.stopAnimating()
                self.ko_updateInviteUi()
            }
        }
    }

    /// 网络状态变更后的分发决策
    private func ko_dispatchNetworkEvent() {
        guard !ko_handleFirstEnter else { return }
        let actions: [() -> Bool] = [
            {
                guard self.ko_netReachable && !self.ko_handleFirstEnter else { return false }
                self.ko_handleFirstEnter = true
                self.ko_autoLoginIfNeeded()
                return true
            },
            {
                guard !self.ko_netReachable && self.ko_onceHasNetwork else { return false }
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                    if !self.ko_netReachable { self.ko_showNetworkAlert() }
                }
                return true
            }
        ]
        for action in actions {
            if action() { break }
        }
    }

    public func ko_registerInviteAndLifecycleNotifications() {
        let registrations: [(Notification.Name, Selector)] = [
            (Notification.Name(rawValue: "GetInviteCode"), #selector(ko_onInviteCode)),
            (UIApplication.didEnterBackgroundNotification, #selector(ko_onBackground)),
            (UIApplication.willEnterForegroundNotification, #selector(ko_onForeground))
        ]
        registrations.forEach {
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
        guard ko_pasteboardCheckPreconditionsMet() else { return }
        guard !ko_hasCheckPasteboard else { return }
        ko_hasCheckPasteboard = true
        guard UIPasteboard.general.hasStrings else { return }
        ko_processPasteboardContent()
    }

    /// 检查剪贴板检查前提条件
    private func ko_pasteboardCheckPreconditionsMet() -> Bool {
        guard let view = ko_presentingViewController?.view, view.superview != nil else { return false }
        guard let codeArea = ko_handles.ko_codeArea, !codeArea.isHidden,
              !CGSizeEqualToSize(.zero, codeArea.bounds.size) else { return false }
        return true
    }

    /// 处理剪贴板内容：区分有效邀请码与无效内容
    private func ko_processPasteboardContent() {
        let pasteString = UIPasteboard.general.string
        let isValidCode = pasteString?.count == 6
        guard isValidCode else {
            SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
            return
        }
        ko_handles.ko_codeTextField?.text = pasteString
        SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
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
        let hiddenViews = [ko_handles.ko_codeArea, ko_handles.ko_switchOtherArea, ko_handles.ko_welcomeLabel]
        let shownViews = [ko_handles.ko_fastArea, ko_handles.ko_switchBackArea]
        hiddenViews.forEach { $0?.isHidden = true }
        shownViews.forEach { $0?.isHidden = false }
        ko_loginPresentation.ko_inviteCode = nil
    }

    public func ko_handleBackTapped() {
        let shownViews = [ko_handles.ko_codeArea, ko_handles.ko_switchOtherArea]
        let hiddenViews = [ko_handles.ko_fastArea, ko_handles.ko_switchBackArea]
        shownViews.forEach { $0?.isHidden = false }
        hiddenViews.forEach { $0?.isHidden = true }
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

    public func ko_updateInviteUi() {
        ko_handleFirstEnter = true
        ko_handles.ko_indicatorView?.stopAnimating()

        let isReviewMode = ko_loginPresentation.ko_showInvite && !ko_showFastEntry
        let map = ko_resolveInviteVisibilityMap(reviewMode: isReviewMode)
        ko_applyFullVisibility(map)

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            self.ko_checkPasteboard()
            if !self.ko_netReachable {
                self.ko_showNetworkAlert()
            }
        }
    }

    /// 根据审核模式生成完整的视图显隐配置表
    private func ko_resolveInviteVisibilityMap(reviewMode: Bool) -> KoViewVisibilityMap {
        let shouldShowOther = ko_loginPresentation.ko_forceShowOtherMethod == true || ko_showFastEntry
        if reviewMode {
            return KoViewVisibilityMap(
                contentHidden: false,
                codeAreaHidden: true,
                fastAreaHidden: false,
                switchOtherHidden: true,
                welcomeHidden: false,
                switchBackHidden: true
            )
        } else {
            return KoViewVisibilityMap(
                contentHidden: false,
                codeAreaHidden: false,
                fastAreaHidden: true,
                switchOtherHidden: !shouldShowOther,
                welcomeHidden: true,
                switchBackHidden: true
            )
        }
    }

    /// 将完整配置表应用到所有子视图
    private func ko_applyFullVisibility(_ map: KoViewVisibilityMap) {
        ko_handles.ko_contentView?.isHidden = map.contentHidden
        ko_handles.ko_codeArea?.isHidden = map.codeAreaHidden
        ko_handles.ko_fastArea?.isHidden = map.fastAreaHidden
        ko_handles.ko_switchOtherArea?.isHidden = map.switchOtherHidden
        ko_handles.ko_welcomeLabel?.isHidden = map.welcomeHidden
        ko_handles.ko_switchBackArea?.isHidden = map.switchBackHidden
        ko_presentingViewController?.view.setNeedsLayout()
        ko_presentingViewController?.view.layoutIfNeeded()
        DispatchQueue.main.async { [weak self] in
            self?.ko_presentingViewController?.view.setNeedsLayout()
            self?.ko_presentingViewController?.view.layoutIfNeeded()
        }
    }

    // MARK: - 自动登录 / 首次配置

    public func ko_autoLoginIfNeeded() {
        ko_handles.ko_indicatorView?.startAnimating()
        ko_collapseLoginViews()
        let isToCUser = UserDefaults.standard.bool(forKey: "toC")
        ko_routeAutoLoginPath(isToCUser: isToCUser)
    }

    /// 隐藏登录区域所有主要视图
    private func ko_collapseLoginViews() {
        ko_handles.ko_contentView?.isHidden = true
        ko_handles.ko_codeArea?.isHidden = true
        ko_handles.ko_switchOtherArea?.isHidden = true
    }

    /// 按 toC 标记分发登录路径
    private func ko_routeAutoLoginPath(isToCUser: Bool) {
        if isToCUser {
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

    @objc public func ko_onFirstStart() {
        ko_handles.ko_indicatorView?.startAnimating()
        ko_loginPresentation.ko_fetchRemoteAppConfig { [weak self] success in
            guard let self = self else { return }
            switch success {
            case true:
                self.ko_updateInviteUi()
            case false:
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
        let succeeded = (data["result"] as? Bool) == true
        if succeeded {
            ko_handleLoginSuccess()
        } else {
            ko_handleLoginFailure(data: data)
        }
    }

    /// 登录成功后的导航与邀请码绑定
    private func ko_handleLoginSuccess() {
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

    /// 登录失败后的降级与错误展示
    private func ko_handleLoginFailure(data: [String: Any]) {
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
