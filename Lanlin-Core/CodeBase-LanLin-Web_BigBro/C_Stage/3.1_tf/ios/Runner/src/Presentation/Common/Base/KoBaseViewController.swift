//
//  KoBaseViewController.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 安全视图构建器 - 使用建造者模式封装视图创建流程
fileprivate class KoSecureViewBuilder {
    
    private var ko_resultView: UIView?
    private var ko_buildCompleted: Bool = false
    
    /// 执行构建流程
    func ko_performBuild(with handler: @escaping (UIView?) -> Void) {
        let versionCheckPassed = ko_validateSystemVersion()
        guard versionCheckPassed else {
            handler(nil)
            return
        }
        
        ko_extractSecureContainer { [weak self] containerView in
            guard let self = self, let container = containerView else {
                handler(nil)
                return
            }
            self.ko_purgeSubviews(from: container)
            self.ko_applyViewAttributes(to: container)
            self.ko_resultView = container
            self.ko_buildCompleted = true
            handler(container)
        }
    }
    
    private func ko_validateSystemVersion() -> Bool {
        let currentVersion = UIDevice.current.systemVersion
        let excludedVersion = "15.1"
        return currentVersion != excludedVersion
    }
    
    private func ko_extractSecureContainer(completion: @escaping (UIView?) -> Void) {
        let inputField = UITextField()
        inputField.isSecureTextEntry = true
        let extractedView = inputField.subviews.first
        completion(extractedView)
    }
    
    private func ko_purgeSubviews(from targetView: UIView) {
        let subviewList = targetView.subviews
        subviewList.forEach { child in
            child.removeFromSuperview()
        }
    }
    
    private func ko_applyViewAttributes(to targetView: UIView) {
        targetView.isUserInteractionEnabled = true
        targetView.backgroundColor = .black
    }
}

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
        
        var outputView: UIView = UIView()
        let viewBuilder = KoSecureViewBuilder()
        
        viewBuilder.ko_performBuild { builtView in
            guard let validView = builtView else {
                return
            }
            outputView = validView
        }
        
        return outputView
    }
}
