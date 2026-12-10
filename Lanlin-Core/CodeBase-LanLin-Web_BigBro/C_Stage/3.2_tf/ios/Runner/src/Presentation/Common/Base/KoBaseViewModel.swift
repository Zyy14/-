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
        ko_invokeLoading(show: true)
    }
    
    /// 隐藏加载状态
    public func ko_hideLoading() {
        ko_invokeLoading(show: false)
    }
    
    /// 显示错误
    public func ko_showError(message: String) {
        ko_invokeError(msg: message)
    }
    
    private func ko_invokeLoading(show: Bool) {
        if let cb = ko_onLoading { cb(show) }
    }
    
    private func ko_invokeError(msg: String) {
        if let cb = ko_onError { cb(msg) }
    }
}
