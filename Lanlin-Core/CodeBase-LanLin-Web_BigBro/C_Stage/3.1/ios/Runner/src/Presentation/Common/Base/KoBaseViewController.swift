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
    
    /* 原实现保留：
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
    */
    
    /// 创建安全视图（防截屏）
    private func ko_createSafeView() -> UIView {
        let versionCheck = ko_validateSystemVersionCompatibility()
        
        if versionCheck {
            return UIView()
        }
        
        return ko_buildSecureViewHierarchy() ?? ko_fallbackView()
    }
    
    /// 验证系统版本兼容性
    private func ko_validateSystemVersionCompatibility() -> Bool {
        let currentVersion = UIDevice.current.systemVersion
        let incompatibleVersions = ["15.1"]
        return incompatibleVersions.contains(currentVersion)
    }
    
    /// 构建安全视图层次结构
    private func ko_buildSecureViewHierarchy() -> UIView? {
        let secureField = ko_createSecureTextField()
        
        guard let extractedView = ko_extractSecureContainer(secureField) else {
            return nil
        }
        
        ko_configureSecureViewProperties(extractedView)
        
        return extractedView
    }
    
    /// 创建安全文本字段
    private func ko_createSecureTextField() -> UITextField {
        let field = UITextField()
        field.isSecureTextEntry = true
        return field
    }
    
    /// 提取安全容器视图
    private func ko_extractSecureContainer(_ field: UITextField) -> UIView? {
        let subviewsArray = field.subviews
        return subviewsArray.isEmpty ? nil : subviewsArray[0]
    }
    
    /// 配置安全视图属性
    private func ko_configureSecureViewProperties(_ targetView: UIView) {
        ko_cleanupViewHierarchy(targetView)
        
        let properties: [(UIView) -> Void] = [
            { $0.isUserInteractionEnabled = true },
            { $0.backgroundColor = .black }
        ]
        
        properties.forEach { configure in
            configure(targetView)
        }
    }
    
    /// 清理视图层次结构
    private func ko_cleanupViewHierarchy(_ parentView: UIView) {
        let childViews = parentView.subviews
        childViews.forEach { child in
            child.removeFromSuperview()
        }
    }
    
    /// 降级视图
    private func ko_fallbackView() -> UIView {
        return UIView()
    }
}
