//
//  KoBaseViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 基础ViewModel
public class KoBaseViewModel {
    
    // MARK: - Properties
    public var ko_onError: ((String) -> Void)?
    public var ko_onLoading: ((Bool) -> Void)?
    
    // MARK: - Protected Methods
    
    /// 显示加载状态
    public func ko_showLoading() {
        ko_updateLoadingState(isLoading: true)
    }
    
    /// 隐藏加载状态
    public func ko_hideLoading() {
        ko_updateLoadingState(isLoading: false)
    }
    
    /// 显示错误
    public func ko_showError(message: String) {
        guard let callback = ko_onError else {
            return
        }
        let text = message
        callback(text)
    }

    /// 更新加载状态
    private func ko_updateLoadingState(isLoading: Bool) {
        ko_onLoading?(isLoading)
    }
}
