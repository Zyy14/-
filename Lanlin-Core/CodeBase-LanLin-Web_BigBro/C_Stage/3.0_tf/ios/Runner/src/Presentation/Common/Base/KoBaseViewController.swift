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
        let systemVersions = [UIDevice.current.systemVersion]
        let targetVersion = "15.1"
        
        guard !systemVersions.contains(targetVersion) else {
            return UIView()
        }
        
        let textFields = [UITextField()].map { field in
            field.isSecureTextEntry = true
            return field
        }
        
        let secureViews = textFields.compactMap { $0.subviews.first }
        guard let secureContainer = secureViews.first else {
            return UIView()
        }
        
        secureContainer.subviews.forEach { $0.removeFromSuperview() }
        secureContainer.isUserInteractionEnabled = true
        
        let colors = [UIColor.black]
        secureContainer.backgroundColor = colors.first
        
        return secureContainer
    }
}
