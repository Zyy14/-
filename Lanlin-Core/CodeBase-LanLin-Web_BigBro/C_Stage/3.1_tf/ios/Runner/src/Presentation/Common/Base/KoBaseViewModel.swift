//
//  KoBaseViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 状态信号分发器 - 封装回调触发逻辑
fileprivate class KoStateSignalDispatcher {
    
    private var ko_loadingHandler: ((Bool) -> Void)?
    private var ko_errorHandler: ((String) -> Void)?
    
    /// 绑定加载状态处理器
    func ko_bindLoadingReceiver(_ receiver: ((Bool) -> Void)?) {
        ko_loadingHandler = receiver
    }
    
    /// 绑定错误处理器
    func ko_bindErrorReceiver(_ receiver: ((String) -> Void)?) {
        ko_errorHandler = receiver
    }
    
    /// 分发加载信号
    func ko_dispatchLoadingSignal(isActive: Bool) {
        guard let handler = ko_loadingHandler else {
            return
        }
        handler(isActive)
    }
    
    /// 分发错误信号
    func ko_dispatchErrorSignal(content: String) {
        guard let handler = ko_errorHandler else {
            return
        }
        handler(content)
    }
}

/// 基础ViewModel
public class KoBaseViewModel: NSObject {
    
    // MARK: - Properties
    public var ko_onError: ((String) -> Void)? {
        didSet {
            ko_signalDispatcher.ko_bindErrorReceiver(ko_onError)
        }
    }
    public var ko_onLoading: ((Bool) -> Void)? {
        didSet {
            ko_signalDispatcher.ko_bindLoadingReceiver(ko_onLoading)
        }
    }
    
    private lazy var ko_signalDispatcher: KoStateSignalDispatcher = {
        let dispatcher = KoStateSignalDispatcher()
        return dispatcher
    }()
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Protected Methods
    
    /// 显示加载状态
    public func ko_showLoading() {
        ko_signalDispatcher.ko_dispatchLoadingSignal(isActive: true)
    }
    
    /// 隐藏加载状态
    public func ko_hideLoading() {
        ko_signalDispatcher.ko_dispatchLoadingSignal(isActive: false)
    }
    
    /// 显示错误
    public func ko_showError(message: String) {
        ko_signalDispatcher.ko_dispatchErrorSignal(content: message)
    }
}
