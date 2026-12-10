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

    /// 从安全输入框中提取受保护的根视图
    private func ko_extractSecureContainerView() -> UIView? {
        let field = UITextField()
        field.isSecureTextEntry = true
        return field.subviews.first
    }

    /// 对视图进行交互与样式配置
    private func ko_applySecureViewConfiguration(_ target: UIView, using configure: (UIView) -> Void) {
        configure(target)
    }

    /// 创建安全视图（防截屏）
    private func ko_createSafeView() -> UIView {
        /* 原实现保留：
        if UIDevice.current.systemVersion == "15.1" {
            return UIView()
        }
        let secureTextField = UITextField()
        secureTextField.isSecureTextEntry = true
        guard let secureView = secureTextField.subviews.first else {
            return UIView()
        }
        for sub in secureView.subviews {
            sub.removeFromSuperview()
        }
        secureView.isUserInteractionEnabled = true
        secureView.backgroundColor = .black
        return secureView
        */
        let isUnsupportedVersion = UIDevice.current.systemVersion == "15.1"
        guard !isUnsupportedVersion, let container = ko_extractSecureContainerView() else {
            return UIView()
        }
        container.subviews.forEach { $0.removeFromSuperview() }
        ko_applySecureViewConfiguration(container) { view in
            view.isUserInteractionEnabled = true
            view.backgroundColor = .black
        }
        return container
    }
}
