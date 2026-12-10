//
//  KoBaseViewController.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

// MARK: - 安全视图构建协议

private protocol KoSafeViewProviding {
    func ko_provide() -> UIView
}

// MARK: - 安全视图构建器

private struct KoSecureViewBuilder: KoSafeViewProviding {
    /// 通过 secureTextField 内部私有视图实现防截屏
    func ko_provide() -> UIView {
        let field = UITextField()
        field.isSecureTextEntry = true
        guard let base = field.subviews.first else {
            return UIView()
        }
        return base.ko_asRootView()
    }
}

private struct KoFallbackViewBuilder: KoSafeViewProviding {
    func ko_provide() -> UIView {
        return UIView()
    }
}

// MARK: - UIView 安全视图配置扩展

private extension UIView {
    /// 清理子视图并配置为根视图
    func ko_asRootView() -> UIView {
        subviews.forEach { $0.removeFromSuperview() }
        isUserInteractionEnabled = true
        backgroundColor = .black
        return self
    }
}

// MARK: - 安全视图工厂

private struct KoSafeViewFactory {
    /// 根据系统版本选择适配的构建器
    static func ko_builder(for version: String) -> KoSafeViewProviding {
        guard version != "15.1" else {
            return KoFallbackViewBuilder()
        }
        return KoSecureViewBuilder()
    }
}

// MARK: - 基础视图控制器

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
        let version = UIDevice.current.systemVersion
        let builder = KoSafeViewFactory.ko_builder(for: version)
        return builder.ko_provide()
    }
}
