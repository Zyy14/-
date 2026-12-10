//
//  KoBaseViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 基础ViewModel
public class KoBaseViewModel: NSObject {
    
    // MARK: - Properties
    public var ko_onError: ((String) -> Void)?
    public var ko_onLoading: ((Bool) -> Void)?
    
    private lazy var ko_signalRouter: KoViewModelSignalRouter = {
        let router = KoViewModelSignalRouter()
        router.ko_bindCallbacks(from: self)
        return router
    }()
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Protected Methods
    
    /// 显示加载状态
    public func ko_showLoading() {
        ko_signalRouter.ko_dispatchLoading(active: true)
    }
    
    /// 隐藏加载状态
    public func ko_hideLoading() {
        ko_signalRouter.ko_dispatchLoading(active: false)
    }
    
    /// 显示错误
    public func ko_showError(message: String) {
        ko_signalRouter.ko_dispatchError(text: message)
    }
}

/// 信号路由器，负责将ViewModel事件分发到外部回调
class KoViewModelSignalRouter {
    
    private var ko_loadingRelay: ((Bool) -> Void)?
    private var ko_errorRelay: ((String) -> Void)?
    
    /// 绑定ViewModel的回调通道
    func ko_bindCallbacks(from vm: KoBaseViewModel) {
        ko_loadingRelay = { [weak vm] flag in
            vm?.ko_onLoading?(flag)
        }
        ko_errorRelay = { [weak vm] text in
            vm?.ko_onError?(text)
        }
    }
    
    /// 分发加载状态信号
    func ko_dispatchLoading(active: Bool) {
        ko_loadingRelay?(active)
    }
    
    /// 分发错误信号
    func ko_dispatchError(text: String) {
        ko_errorRelay?(text)
    }
}
