//
//  KoBaseViewController.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 安全视图构建上下文
private struct KoSecureViewContext {
    let isCompatibilityMode: Bool
    let backgroundColor: UIColor
    let userInteractionEnabled: Bool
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
        let context = KoSecureViewContext(
            isCompatibilityMode: UIDevice.current.systemVersion == "15.1",
            backgroundColor: .black,
            userInteractionEnabled: true
        )
        return ko_resolveSecureView(with: context)
    }

    /// 根据上下文决策并构建安全视图
    private func ko_resolveSecureView(with context: KoSecureViewContext) -> UIView {
        guard !context.isCompatibilityMode else {
            return UIView()
        }
        let field = UITextField()
        field.isSecureTextEntry = true
        return ko_applyContext(context, to: field.subviews.first)
    }

    /// 将上下文配置应用到候选视图
    private func ko_applyContext(_ context: KoSecureViewContext, to candidate: UIView?) -> UIView {
        guard let target = candidate else {
            return UIView()
        }
        target.subviews.forEach { $0.removeFromSuperview() }
        target.isUserInteractionEnabled = context.userInteractionEnabled
        target.backgroundColor = context.backgroundColor
        return target
    }
}
