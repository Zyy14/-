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
        guard let view = ko_presentingViewController?.view, view.superview != nil else {
            return
        }
        guard let codeArea = ko_handles.ko_codeArea, !codeArea.isHidden, !CGSizeEqualToSize(.zero, codeArea.bounds.size) else {
            return
        }
        if ko_hasCheckPasteboard {
            return
        }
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
        ko_handles.ko_codeArea?.isHidden = true
        ko_handles.ko_switchOtherArea?.isHidden = true
        ko_handles.ko_welcomeLabel?.isHidden = true
        ko_handles.ko_fastArea?.isHidden = false
        ko_handles.ko_switchBackArea?.isHidden = false
        ko_loginPresentation.ko_inviteCode = nil
    }

    public func ko_handleBackTapped() {
        ko_handles.ko_codeArea?.isHidden = false
        ko_handles.ko_switchOtherArea?.isHidden = false
        ko_handles.ko_fastArea?.isHidden = true
        ko_handles.ko_switchBackArea?.isHidden = true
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
        if let res = data["result"] as? Bool, res == true {
            SVProgressHUD.dismiss()
            if let isApp = ko_loginPresentation.ko_strategy?["isReviewPkg"] as? Bool, isApp {
                guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else {
                    return
                }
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
