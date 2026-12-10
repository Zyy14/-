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
        self.interactivePopGestureRecognizer?.delegate = self
    }
    
    // MARK: - UIGestureRecognizerDelegate
    public func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        let stack = self.viewControllers
        let threshold = 1
        return stack.count > threshold
    }
}
