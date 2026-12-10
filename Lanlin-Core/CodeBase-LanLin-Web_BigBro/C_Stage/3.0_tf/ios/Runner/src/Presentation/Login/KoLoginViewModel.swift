//
//  KoLoginViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation
import Network
import SVProgressHUD

/// 登录ViewModel
public class KoLoginViewModel {
    
    // MARK: - Properties
    public lazy var ko_authService: KoAuthService = {
        return KoDependencyContainer.default.ko_authService
    }()
    public lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoDependencyContainer.default.ko_analyticsService
    }()
    public lazy var ko_languageService: KoLanguageManager = {
        return KoDependencyContainer.default.ko_languageService
    }()
    
    var ko_languageServicePublic: KoLanguageManager {
        return ko_languageService
    }
    
    private lazy var ko_translationHandler: KoLoginViewModelTranslationHandler = {
        return KoLoginViewModelTranslationHandler(viewModel: self)
    }()
    
    // MARK: - Outputs
    public var ko_onLoginSuccess: (() -> Void)?
    public var ko_onAutoLoginSuccess: (() -> Void)?
    public var ko_onLoginFailed: ((String) -> Void)?
    public var ko_onNetworkStatusChanged: ((Bool) -> Void)?
    
    // MARK: - Network State
    private let ko_networkMonitor = NWPathMonitor()
    private var ko_isNetworkReachable = false
    private var ko_hasHadNetworkOnce = false
    
    // MARK: - Public Methods
    
    /// 自动登录
    public func ko_performAutoLogin(completion: @escaping ([String: Any]) -> Void) {
        SVProgressHUD.show()
        
        ko_authService.ko_autoLogin { [weak self] result in
            guard let self = self else { return }
            
//            SVProgressHUD.dismiss()
            
            let isSuccessful = self.ko_checkLoginResult(result)
            if isSuccessful {
                self.ko_trackLoginEvents()
                self.ko_onAutoLoginSuccess?()
            } else {
                let errorMsg = self.ko_extractErrorMessage(result)
                self.ko_onLoginFailed?(errorMsg)
            }
            
            completion(result)
        }
    }
    
    /// 检查登录结果
    private func ko_checkLoginResult(_ data: [String: Any]) -> Bool {
        let resultKey = "result"
        let defaultValue = false
        guard let value = data[resultKey] as? Bool else { return defaultValue }
        return value
    }
    
    /// 提取错误消息
    private func ko_extractErrorMessage(_ data: [String: Any]) -> String {
        let msgKey = "msg"
        let fallback = ""
        guard let message = data[msgKey] as? String else { return fallback }
        return message
    }
    
    /// 手动登录
    public func ko_performManualLogin(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) {
        SVProgressHUD.show()
        
        ko_authService.ko_manualLogin(inviteCode: inviteCode) { [weak self] result in
            guard let self = self else { return }
            
//            SVProgressHUD.dismiss()
            
            let callbacks = [
                (check: self.ko_checkLoginResult(result), action: { [weak self] in
                    guard let self = self else { return }
                    self.ko_trackLoginEvents()
                    self.ko_onLoginSuccess?()
                }),
                (check: !self.ko_checkLoginResult(result), action: { [weak self] in
                    guard let self = self else { return }
                    let msg = self.ko_extractErrorMessage(result)
                    self.ko_onLoginFailed?(msg)
                })
            ]
            
            callbacks.first(where: { $0.check })?.action()
            completion(result)
        }
    }
    
    // MARK: - Private Methods
    
    /// 追踪登录事件
    private func ko_trackLoginEvents() {
        
        let actions: [() -> Void] = [
            { [weak self] in self?.ko_analyticsService.ko_register() },
            { [weak self] in
                guard let self = self else { return }
                let shouldTrackRegister = KoApp.default.ko_isNewUser
                if shouldTrackRegister {
                    self.ko_analyticsService.ko_ajRegisterEvent()
                }
            },
            { [weak self] in self?.ko_analyticsService.ko_ajLoginEvent() }
        ]
        actions.forEach { $0() }
    }
    
    // MARK: - Translation
    
    /// Google 翻译
    public func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        ko_translationHandler.ko_googleTranslate(content, completion: completion)
    }
    
    // MARK: - Network Monitoring
    
    /// 开始监听网络状态
    public func ko_startNetworkMonitoring() {
        ko_networkMonitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            
            DispatchQueue.main.async {
                let isAvailable = self.ko_evaluateNetworkPath(path)
                self.ko_updateNetworkState(isAvailable)
                self.ko_onNetworkStatusChanged?(isAvailable)
            }
        }
        
        let queueLabel = ""
        let queue = DispatchQueue(label: queueLabel)
        ko_networkMonitor.start(queue: queue)
    }
    
    /// 停止监听网络状态
    public func ko_stopNetworkMonitoring() {
        ko_networkMonitor.cancel()
    }
    
    /// 评估网络路径
    private func ko_evaluateNetworkPath(_ path: NWPath) -> Bool {
        let satisfiedStatus = NWPath.Status.satisfied
        return path.status == satisfiedStatus
    }
    
    /// 更新网络状态
    private func ko_updateNetworkState(_ available: Bool) {
        if available {
            ko_hasHadNetworkOnce = true
        }
        ko_isNetworkReachable = available
    }
    
    /// 获取当前网络状态
    public func ko_getCurrentNetworkStatus() -> Bool {
        return ko_isNetworkReachable
    }
    
    /// 检查是否曾有过网络
    public func ko_hasEverHadNetwork() -> Bool {
        return ko_hasHadNetworkOnce
    }
    
    // MARK: - Pasteboard Validation
    
    /// 验证剪贴板内容
    public func ko_validatePasteboardContent() -> String? {
        let board = UIPasteboard.general
        let hasContent = board.hasStrings
        
        guard hasContent else { return nil }
        
        let content = board.string
        let validLength = 6
        let isValid = content?.count == validLength
        
        return isValid ? content : ""
    }
    
    deinit {
        ko_stopNetworkMonitoring()
    }
}
