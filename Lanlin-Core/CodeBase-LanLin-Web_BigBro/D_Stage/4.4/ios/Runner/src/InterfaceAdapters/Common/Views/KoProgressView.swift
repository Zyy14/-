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
    
    /// 动画配置闭包表：key=true/false，对应有动画/无动画两种事务配置行为
    private var ko_transactionHandlers: [Bool: (UILabel) -> Void] = [:]
    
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
        
        // 逻辑要求：新进度必须大于等于现有进度
        let target = max(0, min(1, progress))
        guard target >= ko_currentProgress else { return }
        ko_currentProgress = target
        
        CATransaction.begin()
        ko_transactionHandlers[animated]?(ko_percentLabel)
        // 核心：改变 strokeEnd 而非重绘 Path
        ko_progressLayer.strokeEnd = target
        ko_percentLabel.text = String(format: "%d%%", Int(target * 100))
        CATransaction.commit()
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        
        backgroundColor = .clear
        
        // 1. 底色轨道
        ko_trackLayer = ko_buildTrackLayer()
        layer.addSublayer(ko_trackLayer)
        
        // 2. 渐变承载层 + 进度遮罩 (关键重构)
        let (gradient, mask) = ko_buildGradientAndMask()
        ko_gradientLayer = gradient
        ko_progressLayer = mask
        layer.addSublayer(ko_gradientLayer)
        
        // 4. 百分比标签
        ko_percentLabel = ko_buildPercentLabel()
        addSubview(ko_percentLabel)
        
        ko_bindTransactionHandlers()
    }
    
    private func ko_refreshLayout() {
        
        let h = bounds.height
        let r = h / 2
        
        // 配置描边路径：居中横线，宽度等于 bounds.height
        // 这样 strokeEnd 的变化就是纯粹的横向涂抹，圆角由 lineCap 保持
        let pathBuilder: (CGFloat, CGFloat) -> CGPath = { radius, width in
            let p = UIBezierPath()
            p.move(to: CGPoint(x: radius, y: radius))
            p.addLine(to: CGPoint(x: width - radius, y: radius))
            return p.cgPath
        }
        
        [(ko_trackLayer, true), (ko_gradientLayer, false)].forEach { (sublayer, needsRadius) in
            sublayer.frame = bounds
            if needsRadius { sublayer.cornerRadius = r }
        }
        ko_percentLabel.frame = bounds
        
        ko_progressLayer.path = pathBuilder(r, bounds.width)
        ko_progressLayer.lineWidth = h
        
        // 保持当前进度显示
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
    }
    
    // MARK: - Layer Builders
    
    /// 构建底色轨道层
    private func ko_buildTrackLayer() -> CALayer {
        let track = CALayer()
        track.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
        return track
    }
    
    /// 构建渐变层及其进度遮罩，返回二元组
    private func ko_buildGradientAndMask() -> (CAGradientLayer, CAShapeLayer) {
        let gradient = CAGradientLayer()
        gradient.startPoint = CGPoint(x: 0, y: 0.5)
        gradient.endPoint = CGPoint(x: 1, y: 0.5)
        gradient.colors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        
        let shape = CAShapeLayer()
        shape.fillColor = UIColor.clear.cgColor
        shape.strokeColor = UIColor.black.cgColor // 遮罩颜色不重要，Alpha有效即可
        shape.lineCap = .round // 关键：端点圆润
        shape.strokeStart = 0
        shape.strokeEnd = 0
        gradient.mask = shape
        
        return (gradient, shape)
    }
    
    /// 构建百分比标签
    private func ko_buildPercentLabel() -> UILabel {
        let label = UILabel()
        label.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        label.textColor = .white
        label.textAlignment = .center
        return label
    }
    
    /// 将动画/无动画配置注册为闭包，通过Bool键分发替代if-else分支
    private func ko_bindTransactionHandlers() {
        ko_transactionHandlers[true] = { label in
            // 使用更自然的 spring 感或标准 easeOut
            CATransaction.setAnimationDuration(0.6)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
            let transition = CATransition()
            transition.duration = 0.25
            transition.type = .fade
            label.layer.add(transition, forKey: nil)
        }
        ko_transactionHandlers[false] = { _ in
            CATransaction.setDisableActions(true)
        }
    }
}
