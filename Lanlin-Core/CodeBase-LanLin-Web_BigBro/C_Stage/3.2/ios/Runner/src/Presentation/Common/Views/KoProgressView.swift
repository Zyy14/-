//
//  KoProgressView.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 进度条视图
public final class KoProgressView: UIView {
    
    private var ko_trackLayer: CALayer!
    private var ko_progressLayer: CAShapeLayer!
    private var ko_gradientLayer: CAGradientLayer!
    private var ko_percentLabel: UILabel!
    private var ko_currentProgress: CGFloat = 0
    
    // MARK: - Lifecycle
    public override init(frame: CGRect) {
        super.init(frame: frame)
        ko_setupLayers()
    }
    
    required init?(coder: NSCoder) {
        super.init(coder: coder)
        ko_setupLayers()
    }
    
    public override func layoutSubviews() {
        super.layoutSubviews()
        ko_refreshLayout()
    }
    
    // MARK: - Public
    public func ko_setProgress(progress: CGFloat, animated: Bool = true) {
        var clampedProgress = progress
        if progress < 0 {
            clampedProgress = 0
        } else if progress > 1 {
            clampedProgress = 1
        }
        
        // 逻辑要求：新进度必须大于等于现有进度
        if clampedProgress < ko_currentProgress {
            return
        }
        
        ko_currentProgress = clampedProgress
        
        if animated {
            // 使用更自然的 spring 感或标准 easeOut
            CATransaction.begin()
            CATransaction.setAnimationDuration(0.6)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
            
            ko_progressLayer.strokeEnd = clampedProgress
            
            let textTransition = CATransition()
            textTransition.duration = 0.25
            textTransition.type = .fade
            ko_percentLabel.layer.add(textTransition, forKey: nil)
            ko_percentLabel.text = String(format: "%d%%", Int(clampedProgress * 100))
            
            CATransaction.commit()
        } else {
            // 核心：改变 strokeEnd 而非重绘 Path
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            ko_progressLayer.strokeEnd = clampedProgress
            ko_percentLabel.text = String(format: "%d%%", Int(clampedProgress * 100))
            CATransaction.commit()
        }
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        backgroundColor = .clear
        
        // 1. 底色轨道
        let trackBgColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
        ko_trackLayer = CALayer()
        ko_trackLayer.backgroundColor = trackBgColor
        layer.addSublayer(ko_trackLayer)
        
        // 3. 进度遮罩（先创建）(关键重构)
        ko_progressLayer = CAShapeLayer()
        ko_progressLayer.strokeStart = 0
        ko_progressLayer.strokeEnd = 0
        ko_progressLayer.lineCap = .round // 关键：端点圆润
        ko_progressLayer.strokeColor = UIColor.black.cgColor // 遮罩颜色不重要，Alpha有效即可
        ko_progressLayer.fillColor = UIColor.clear.cgColor
        
        // 2. 渐变承载层（后创建）
        ko_gradientLayer = CAGradientLayer()
        ko_gradientLayer.endPoint = CGPoint(x: 1, y: 0.5)
        ko_gradientLayer.startPoint = CGPoint(x: 0, y: 0.5)
        
        let colorArray: [CGColor] = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        ko_gradientLayer.colors = colorArray
        ko_gradientLayer.mask = ko_progressLayer
        
        layer.addSublayer(ko_gradientLayer)
        
        // 4. 百分比标签（最后添加，确保在最上层）
        ko_percentLabel = UILabel()
        ko_percentLabel.textAlignment = .center
        ko_percentLabel.textColor = .white
        ko_percentLabel.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        addSubview(ko_percentLabel)
    }
    
    private func ko_refreshLayout() {
        let h = bounds.height
        let r = h / 2
        
        // 配置描边路径：居中横线，宽度等于 bounds.height
        // 这样 strokeEnd 的变化就是纯粹的横向涂抹，圆角由 lineCap 保持
        let progressPath = UIBezierPath()
        let centerY = r
        progressPath.move(to: CGPoint(x: r, y: centerY))
        progressPath.addLine(to: CGPoint(x: bounds.width - r, y: centerY))
        
        ko_progressLayer.lineWidth = h
        ko_progressLayer.path = progressPath.cgPath
        
        ko_trackLayer.cornerRadius = r
        ko_trackLayer.frame = bounds
        
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds
        
        // 保持当前进度显示
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        CATransaction.commit()
        
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
    }
}
