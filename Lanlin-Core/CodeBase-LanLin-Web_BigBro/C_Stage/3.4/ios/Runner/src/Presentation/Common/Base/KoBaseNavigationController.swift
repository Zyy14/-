//
//  KoBaseNavigationController.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 基础导航控制器
public class KoBaseNavigationController: UINavigationController, UIGestureRecognizerDelegate {
    
    // MARK: - Lifecycle
    public override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupInteractivePopGesture()
    }
    
    // MARK: - UIGestureRecognizerDelegate
    public func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        let count = viewControllers.count
        if count <= 1 {
            return false
        }
        return true
    }

    /// 配置侧滑返回手势
    private func ko_setupInteractivePopGesture() {
        interactivePopGestureRecognizer?.delegate = self
    }
}
