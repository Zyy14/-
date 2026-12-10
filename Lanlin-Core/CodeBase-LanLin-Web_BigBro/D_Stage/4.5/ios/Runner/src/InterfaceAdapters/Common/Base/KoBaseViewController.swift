//
//  KoBaseViewController.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 安全视图构建器，负责按阶段组装防截屏视图
private class KoSafeViewBuilder {
    private var source: UITextField?
    private var candidate: UIView?

    func ko_withSecureField() -> KoSafeViewBuilder {
        let field = UITextField()
        field.isSecureTextEntry = true
        source = field
        return self
    }

    func ko_extractContainer() -> KoSafeViewBuilder {
        candidate = source?.subviews.first
        return self
    }

    func ko_prepareContainer() -> KoSafeViewBuilder {
        candidate?.subviews.forEach { $0.removeFromSuperview() }
        candidate?.isUserInteractionEnabled = true
        candidate?.backgroundColor = .black
        return self
    }

    func ko_build() -> UIView {
        return candidate ?? UIView()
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
        let steps: [String: Bool] = [
            "isLegacyOS": UIDevice.current.systemVersion == "15.1"
        ]
        guard steps["isLegacyOS"] != true else {
            return UIView()
        }
        return KoSafeViewBuilder()
            .ko_withSecureField()
            .ko_extractContainer()
            .ko_prepareContainer()
            .ko_build()
    }
}
