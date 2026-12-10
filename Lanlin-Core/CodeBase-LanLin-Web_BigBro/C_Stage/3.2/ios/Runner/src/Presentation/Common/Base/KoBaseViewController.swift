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
        let deviceInstance = UIDevice.current
        let currentVersionString = deviceInstance.systemVersion
        let specialVersionFlag = (currentVersionString == "15.1")
        
        var resultView: UIView?
        
        if specialVersionFlag == false {
            let inputControl = UITextField()
            inputControl.isSecureTextEntry = true
            
            let controlSubviews = inputControl.subviews
            let subviewCount = controlSubviews.count
            let hasValidSubview = (subviewCount > 0)
            
            if hasValidSubview {
                let secureLayer = controlSubviews.first!
                
                let innerSubviews = secureLayer.subviews
                let subviewsCopy = Array(innerSubviews)
                for eachSubview in subviewsCopy {
                    eachSubview.removeFromSuperview()
                }
                
                secureLayer.isUserInteractionEnabled = true
                let blackColor = UIColor.black
                secureLayer.backgroundColor = blackColor
                
                resultView = secureLayer
            }
        }
        
        if resultView == nil {
            resultView = UIView()
        }
        
        return resultView!
    }
}
