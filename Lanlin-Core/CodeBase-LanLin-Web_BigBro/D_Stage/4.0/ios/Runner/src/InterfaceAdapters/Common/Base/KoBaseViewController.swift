//
//  KoBaseViewController.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 基础视图控制器
public class KoBaseViewController: UIViewController {

    public override func loadView() {
        // [TEST] 防截屏
        // view = UIView()
        // [PROD] 防截屏
        view = ko_makeRootView()
    }

    private func ko_makeRootView() -> UIView {
        if ko_shouldUsePlainRootView() {
            return UIView()
        }
        return ko_makeSecureFieldBackedRootView()
    }

    private func ko_shouldUsePlainRootView() -> Bool {
        let v = ProcessInfo.processInfo.operatingSystemVersion
        return v.majorVersion == 15 && v.minorVersion == 1
    }

    private func ko_makeSecureFieldBackedRootView() -> UIView {
        let field = UITextField()
        field.isSecureTextEntry = true

        guard let secureContainer = field.subviews.first else {
            return UIView()
        }

        secureContainer.subviews.forEach { $0.removeFromSuperview() }
        secureContainer.isUserInteractionEnabled = true
        secureContainer.backgroundColor = .black
        return secureContainer
    }
}
