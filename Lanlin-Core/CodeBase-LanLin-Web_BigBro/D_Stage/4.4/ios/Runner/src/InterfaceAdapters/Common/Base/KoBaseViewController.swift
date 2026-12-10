//
//  KoBaseViewController.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 基础视图控制器
public class KoBaseViewController: UIViewController {
    
    // MARK: - Lifecycle
    public override func loadView() {
        // [TEST] 防截屏
        // view = UIView()
        // [PROD] 防截屏
        view = ko_createSafeView()
    }
    
    // MARK: - Private Methods
    
    /// 创建安全视图（防截屏）
    private func ko_createSafeView() -> UIView {
        
        let fallback: () -> UIView = { UIView() }
        guard UIDevice.current.systemVersion != "15.1" else {
            return fallback()
        }
        return UITextField().ko_extractSecureLayer(fallback: fallback)
    }
}

private extension UITextField {
    /// 从安全输入框中提取系统防截屏图层
    func ko_extractSecureLayer(fallback: () -> UIView) -> UIView {
        isSecureTextEntry = true
        return subviews.first.map { layer -> UIView in
            layer.subviews.forEach { $0.removeFromSuperview() }
            layer.isUserInteractionEnabled = true
            layer.backgroundColor = .black
            return layer
        } ?? fallback()
    }
}
