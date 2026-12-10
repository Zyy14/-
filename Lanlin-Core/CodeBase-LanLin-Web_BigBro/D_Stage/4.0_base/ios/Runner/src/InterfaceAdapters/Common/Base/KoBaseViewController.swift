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
    }
}
