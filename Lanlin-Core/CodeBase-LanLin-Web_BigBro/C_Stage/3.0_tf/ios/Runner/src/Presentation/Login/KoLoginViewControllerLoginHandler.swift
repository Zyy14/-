//
//  KoLoginViewControllerLoginHandler.swift
//  Swift-Web
//
//  Created by Refactor on 2026/01/16.
//

import UIKit
import SVProgressHUD

/// 登录处理辅助类
class KoLoginViewControllerLoginHandler {
    weak var viewController: KoLoginViewController?
    
    init(viewController: KoLoginViewController) {
        self.viewController = viewController
    }
    
    /// 尝试自动登录
    func ko_autoLoginIfNeeded() {
        guard let vc = viewController else { return }
        vc.ko_indicatorView.startAnimating()
        
        let defaults = UserDefaults.standard
        let toCKey = "toC"
        let shouldSkipToC = defaults.bool(forKey: toCKey)
        
        if shouldSkipToC {
            ko_handleDirectNavigation()
        } else {
            ko_performAutoLoginFlow()
        }
    }
    
    /// 处理直接导航
    private func ko_handleDirectNavigation() {
        guard let vc = viewController else { return }
        let viewsToHide = [vc.ko_contentView, vc.ko_codeArea, vc.ko_switchOtherArea]
        viewsToHide.forEach { $0.isHidden = true }
        
        let delay = 0.1
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
            vc.ko_navigateToWebView()
        }
    }
    
    /// 导航到WebView
    func ko_navigateToWebView() {
        guard let vc = viewController else { return }
        let app = UIApplication.shared
        guard let delegate = app.delegate as? AppDelegate else { return }
        
        let webVC = KoWebViewController()
        let navController = KoBaseNavigationController(rootViewController: webVC)
        delegate.window?.rootViewController = navController
        delegate.window?.makeKeyAndVisible()
    }
    
    /// 执行自动登录流程
    private func ko_performAutoLoginFlow() {
        guard let vc = viewController else { return }
        let viewsToHide = [vc.ko_contentView, vc.ko_codeArea, vc.ko_switchOtherArea]
        viewsToHide.forEach { $0.isHidden = true }
        
        vc.ko_viewModel.ko_performAutoLogin { [weak vc] data in
            guard let strongVC = vc else { return }
            strongVC.ko_indicatorView.stopAnimating()
            
            let isSuccess = data["result"] as? Bool ?? false
            if !isSuccess {
                KoDependencyContainer.default.ko_userRepository.ko_clearUser()
                strongVC.ko_onFirstStart()
            }
            
            var modifiedData = data
            let autoLoginKey = "autoLogin"
            modifiedData[autoLoginKey] = true
            strongVC.ko_handleLoginResp(modifiedData)
        }
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any]) {
        guard let vc = viewController else { return }
        let resultKey = "result"
        let isSuccess = data[resultKey] as? Bool ?? false
        
        if isSuccess {
            ko_handleLoginSuccess()
        } else {
            ko_handleLoginFailure(data)
        }
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess() {
        guard let vc = viewController else { return }
        SVProgressHUD.dismiss()
        
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else {
            return
        }
        
        let isReviewPkg = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool ?? false
        
        if isReviewPkg {
            appDelegate.setupMainInterface()
        } else {
            ko_navigateToMainApp(appDelegate)
        }
        
        ko_bindInviteCodeIfNeeded()
    }
    
    /// 导航到主应用
    private func ko_navigateToMainApp(_ delegate: AppDelegate) {
        let toCKey = "toC"
        UserDefaults.standard.removeObject(forKey: toCKey)
        
        let webVC = KoWebViewController()
        let navController = KoBaseNavigationController(rootViewController: webVC)
        delegate.window?.rootViewController = navController
        delegate.window?.makeKeyAndVisible()
        
        let storageKey = "lastLoginId"
        let userId = KoApp.default.ko_userId
        KoKeychain.ko_save(value: userId, key: storageKey)
    }
    
    /// 绑定邀请码（如需要）
    private func ko_bindInviteCodeIfNeeded() {
        guard let code = KoApp.default.ko_inviteCode else { return }
        
        let minLength = 1
        let isValid = code.count >= minLength
        guard isValid else { return }
        
        let codeKey = "code"
        let params = [codeKey: code]
        KoDependencyContainer.default.ko_authService.ko_bindInviteCode(parameters: params) { _ in }
    }
    
    /// 处理登录失败
    private func ko_handleLoginFailure(_ data: [String: Any]) {
        guard let vc = viewController else { return }
        KoApp.default.ko_inviteCode = nil
        
        let autoLoginKey = "autoLogin"
        let isAutoLogin = data[autoLoginKey] as? Bool ?? false
        
        if isAutoLogin {
            SVProgressHUD.dismiss()
            vc.ko_checkPasteboard()
            return
        }
        
        let hasNetwork = vc.ko_viewModel.ko_getCurrentNetworkStatus()
        
        if hasNetwork {
            ko_processErrorMessage(data)
        } else {
            SVProgressHUD.dismiss()
            vc.ko_showNetworkAlert()
        }
    }
    
    /// 处理错误消息
    private func ko_processErrorMessage(_ data: [String: Any]) {
        guard let vc = viewController else { return }
        let msgKey = "msg"
        guard let message = data[msgKey] as? String else {
            SVProgressHUD.dismiss()
            let fallbackMsg = "No Internet Connection".ko_localized
            SVProgressHUD.showInfo(withStatus: fallbackMsg)
            return
        }
        
        let minLength = 1
        let hasContent = message.count >= minLength
        guard hasContent else {
            SVProgressHUD.dismiss()
            let fallbackMsg = "No Internet Connection".ko_localized
            SVProgressHUD.showInfo(withStatus: fallbackMsg)
            return
        }
        
        vc.ko_viewModel.ko_googleTranslate(message) { [weak vc] translatedMsg in
            guard let strongVC = vc else { return }
            SVProgressHUD.dismiss()
            
            let finalMsg = translatedMsg ?? message
            strongVC.ko_showLoginMessage(finalMsg)
        }
    }
}
