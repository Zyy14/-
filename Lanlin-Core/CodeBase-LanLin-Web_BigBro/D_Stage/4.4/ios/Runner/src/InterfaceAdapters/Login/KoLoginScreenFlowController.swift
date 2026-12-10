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
        
        ko_showFastEntry = ko_loginPresentation.ko_hasHistoricalLoginKeychainEntry()
        ko_loginPresentation.ko_fetchRemoteAppConfig { _ in }

        ko_isNetworkAvailable { [weak self] reachable in
            guard let self = self, !self.ko_handleFirstEnter else { return }
            let actions: [Bool: () -> Void] = [
                true: { [weak self] in
                    guard let self = self else { return }
                    self.ko_handleFirstEnter = true
                    self.ko_autoLoginIfNeeded()
                },
                false: { [weak self] in
                    guard let self = self, self.ko_onceHasNetwork else { return }
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                        if !(self.ko_netReachable) {
                            self.ko_showNetworkAlert()
                        }
                    }
                }
            ]
            actions[reachable]?()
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
        
        guard let view = ko_presentingViewController?.view, view.superview != nil else { return }
        guard let codeArea = ko_handles.ko_codeArea, !codeArea.isHidden, !CGSizeEqualToSize(.zero, codeArea.bounds.size) else { return }
        guard !ko_hasCheckPasteboard else { return }
        ko_hasCheckPasteboard = true

        guard UIPasteboard.general.hasStrings else { return }
        let pasteString = UIPasteboard.general.string
        let isInviteCode = pasteString?.count == 6

        let pasteHandlers: [Bool: () -> Void] = [
            true: { [weak self] in
                guard let self = self else { return }
                self.ko_handles.ko_codeTextField?.text = pasteString
                SVProgressHUD.showInfo(withStatus: "The content of the clipboard has been filled in.".ko_localized)
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
                    guard let self = self else { return }
                    if self.ko_netReachable && !self.ko_loginPresentation.ko_hasHistoricalLoginKeychainEntry() {
                        self.ko_handleStartTapped()
                    }
                }
            },
            false: {
                SVProgressHUD.showInfo(withStatus: "The content of the clipboard is not an invitation code.".ko_localized)
            }
        ]
        pasteHandlers[isInviteCode]?()
    }

    // MARK: - 按钮动作

    public func ko_handleStartTapped() {
        
        let inputText = ko_handles.ko_codeTextField?.text ?? ""
        guard inputText.count > 0 else {
            SVProgressHUD.showInfo(withStatus: "Please fill in your invitation code".ko_localized)
            return
        }
        ko_presentingViewController?.view.endEditing(true)
        ko_loginPresentation.ko_inviteCode = inputText
        SVProgressHUD.show()
        ko_viewModel.ko_performManualLogin(inviteCode: inputText) { [weak self] data in
            self?.ko_handleLoginResp(data)
        }
    }

    public func ko_handleNextTapped() {
        
        let viewToggleMap: [(UIView?, Bool)] = [
            (ko_handles.ko_codeArea, true),
            (ko_handles.ko_switchOtherArea, true),
            (ko_handles.ko_welcomeLabel, true),
            (ko_handles.ko_fastArea, false),
            (ko_handles.ko_switchBackArea, false)
        ]
        viewToggleMap.forEach { view, hidden in view?.isHidden = hidden }
        ko_loginPresentation.ko_inviteCode = nil
    }

    public func ko_handleBackTapped() {
        
        let viewToggleMap: [(UIView?, Bool)] = [
            (ko_handles.ko_codeArea, false),
            (ko_handles.ko_switchOtherArea, false),
            (ko_handles.ko_fastArea, true),
            (ko_handles.ko_switchBackArea, true)
        ]
        viewToggleMap.forEach { view, hidden in view?.isHidden = hidden }
        ko_loginPresentation.ko_inviteCode = nil
    }

    public func ko_handleFastTapped() {
        ko_presentingViewController?.view.endEditing(true)
        ko_loginPresentation.ko_inviteCode = nil
        SVProgressHUD.show()
        ko_viewModel.ko_performManualLogin(inviteCode: nil) { [weak self] data in
            self?.ko_handleLoginResp(data)
        }
    }

    // MARK: - 邀请码区域 UI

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

        let isReviewMode = ko_loginPresentation.ko_showInvite && !ko_showFastEntry
        let shouldShowOther = ko_loginPresentation.ko_forceShowOtherMethod == true || ko_showFastEntry

        let modeConfigs: [Bool: [String: Bool]] = [
            true: [
                "content": false, "codeArea": true, "welcome": false,
                "fast": false, "switchOther": true, "switchBack": true
            ],
            false: [
                "content": false, "codeArea": false, "welcome": true,
                "fast": true, "switchOther": !shouldShowOther, "switchBack": true
            ]
        ]

        guard let config = modeConfigs[isReviewMode] else { return }
        ko_handles.ko_contentView?.isHidden = config["content"] ?? false
        ko_handles.ko_codeArea?.isHidden = config["codeArea"] ?? false
        ko_handles.ko_welcomeLabel?.isHidden = config["welcome"] ?? true
        ko_handles.ko_fastArea?.isHidden = config["fast"] ?? true
        ko_handles.ko_switchOtherArea?.isHidden = config["switchOther"] ?? true
        ko_handles.ko_switchBackArea?.isHidden = config["switchBack"] ?? true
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
        [ko_handles.ko_contentView, ko_handles.ko_codeArea, ko_handles.ko_switchOtherArea].forEach { $0?.isHidden = true }

        let isToCMode = UserDefaults.standard.bool(forKey: "toC")
        let loginRoutes: [Bool: () -> Void] = [
            true: { [weak self] in
                guard let self = self else { return }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
                    self.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
                }
            },
            false: { [weak self] in
                guard let self = self else { return }
                self.ko_viewModel.ko_performAutoLogin { [weak self] data in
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
        ]
        loginRoutes[isToCMode]?()
    }

    @objc public func ko_onFirstStart() {
        ko_handles.ko_indicatorView?.startAnimating()
        ko_loginPresentation.ko_fetchRemoteAppConfig { [weak self] success in
            guard let self = self else { return }
            switch success {
            case true:
                self.ko_updateInviteUi()
            case false:
                let failureActions: [Bool: () -> Void] = [
                    true: { SVProgressHUD.showInfo(withStatus: "No Internet Connection".ko_localized) },
                    false: { [weak self] in self?.ko_showNetworkAlert() }
                ]
                failureActions[self.ko_netReachable]?()
            }
            self.ko_handles.ko_indicatorView?.stopAnimating()
        }
    }

    // MARK: - 登录结果

    public func ko_handleLoginResp(_ data: [String: Any]) {
        
        let succeeded = (data["result"] as? Bool) == true
        guard !succeeded else {
            ko_handleLoginSuccess(data)
            return
        }
        ko_handleLoginFailure(data)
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

    // MARK: - 登录结果内部分发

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

    /// 登录失败路径处理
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
        ko_viewModel.ko_googleTranslate(msg) { [weak self] translated in
            guard let self = self else { return }
            SVProgressHUD.dismiss()
            let shown = (translated != nil && translated!.count > 0) ? translated! : msg
            self.ko_showLoginMessage(shown)
        }
    }
}
