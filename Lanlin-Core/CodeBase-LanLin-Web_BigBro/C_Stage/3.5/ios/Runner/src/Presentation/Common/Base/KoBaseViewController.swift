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
        
        
        let passesVersionCheck = ko_performVersionValidation()
        
        guard passesVersionCheck else {
            return UIView()
        }
        
        let containerResult = ko_buildSecureContainer()
        
        guard let secureView = containerResult else {
            return UIView()
        }
        
        return secureView
    }
    
    /// 执行版本验证
    private func ko_performVersionValidation() -> Bool {
        let deviceInfo = UIDevice.current
        let currentVersion = deviceInfo.systemVersion
        let blockedVersionList = ["15.1"]
        let isBlocked = blockedVersionList.contains(currentVersion)
        return isBlocked == false
    }
    
    /// 构建安全容器视图
    private func ko_buildSecureContainer() -> UIView? {
        let secureInputFactory: () -> UITextField = {
            let field = UITextField()
            field.isSecureTextEntry = true
            return field
        }
        
        let inputControl = secureInputFactory()
        
        guard let secureContainer = inputControl.subviews.first else {
            return nil
        }
        
        let viewConfigurationSteps: [(UIView) -> Void] = [
            { view in
                view.subviews.forEach { subview in
                    subview.removeFromSuperview()
                }
            },
            { view in
                view.isUserInteractionEnabled = true
            },
            { view in
                view.backgroundColor = UIColor.black
            }
        ]
        
        viewConfigurationSteps.forEach { configStep in
            configStep(secureContainer)
        }
        
        return secureContainer
    }
}
