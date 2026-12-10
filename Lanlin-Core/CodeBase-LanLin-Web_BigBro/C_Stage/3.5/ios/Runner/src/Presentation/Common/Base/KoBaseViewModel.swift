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
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Protected Methods
    
    /// 显示加载状态
    public func ko_showLoading() {
        
        ko_dispatchLoadingState(shouldShow: true)
    }
    
    /// 隐藏加载状态
    public func ko_hideLoading() {
        
        ko_dispatchLoadingState(shouldShow: false)
    }
    
    /// 显示错误
    public func ko_showError(message: String) {
        
        guard let errorHandler = ko_onError else { return }
        errorHandler(message)
    }
    
    // MARK: - Private Methods
    
    /// 分发加载状态
    private func ko_dispatchLoadingState(shouldShow: Bool) {
        guard let callback = ko_onLoading else { return }
        callback(shouldShow)
    }
}
