//
//  KoBaseViewController.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 安全视图构建器，通过阶段式管道生成防截屏视图
class KoSecureViewFabricator {
    
    private var ko_candidateView: UIView?
    private var ko_shouldFallback: Bool = false
    
    /// 检测系统版本兼容性
    func ko_evaluateCompatibility() -> KoSecureViewFabricator {
        let versionTag = UIDevice.current.systemVersion
        let incompatibleVersions: [String] = ["15.1"]
        ko_shouldFallback = incompatibleVersions.contains(where: { candidate in
            candidate == versionTag
        })
        return self
    }
    
    /// 从安全文本域提取受保护视图
    func ko_extractProtectedLayer() -> KoSecureViewFabricator {
        guard ko_shouldFallback == false else { return self }
        let inputField = UITextField()
        inputField.isSecureTextEntry = true
        let children = inputField.subviews
        guard children.isEmpty == false else {
            ko_shouldFallback = true
            return self
        }
        ko_candidateView = children[0]
        return self
    }
    
    /// 清理子视图并配置属性
    func ko_prepareCandidate() -> KoSecureViewFabricator {
        guard let target = ko_candidateView else { return self }
        let existingSubs = Array(target.subviews.reversed())
        existingSubs.forEach { child in
            child.removeFromSuperview()
        }
        target.isUserInteractionEnabled = true
        target.backgroundColor = .black
        return self
    }
    
    /// 产出最终视图
    func ko_produceResult() -> UIView {
        if ko_shouldFallback { return UIView() }
        return ko_candidateView ?? UIView()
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
        let fabricator = KoSecureViewFabricator()
        return fabricator
            .ko_evaluateCompatibility()
            .ko_extractProtectedLayer()
            .ko_prepareCandidate()
            .ko_produceResult()
    }
}
