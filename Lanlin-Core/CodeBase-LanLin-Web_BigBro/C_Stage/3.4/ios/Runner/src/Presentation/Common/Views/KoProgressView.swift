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
        let normalized = ko_clampedProgress(value: progress)
        if ko_shouldIgnoreProgress(newValue: normalized) {
            return
        }
        ko_currentProgress = normalized
        
        CATransaction.begin()
        ko_configureTransaction(animated: animated)
        ko_applyProgressToLayers(value: normalized)
        CATransaction.commit()
    }
    
    // MARK: - Private Logic
    /// 归一化进度到 0...1
    private func ko_clampedProgress(value: CGFloat) -> CGFloat {
        if value <= 0 {
            return 0
        }
        if value >= 1 {
            return 1
        }
        return value
    }
    
    /// 判断是否需要忽略进度更新
    private func ko_shouldIgnoreProgress(newValue: CGFloat) -> Bool {
        return newValue < ko_currentProgress
    }
    
    /// 配置事务动画参数
    private func ko_configureTransaction(animated: Bool) {
        if animated {
            CATransaction.setAnimationDuration(0.6)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
            
            let transition = CATransition()
            transition.duration = 0.25
            transition.type = .fade
            ko_percentLabel.layer.add(transition, forKey: nil)
        } else {
            CATransaction.setDisableActions(true)
        }
    }
    
    /// 将进度同步到图层和文案
    private func ko_applyProgressToLayers(value: CGFloat) {
        ko_progressLayer.strokeEnd = value
        ko_percentLabel.text = String(format: "%d%%", Int(value * 100))
    }
    
    private func ko_setupLayers() {
        backgroundColor = .clear
        
        let setupSteps: [() -> Void] = [
            { self.ko_setupTrackLayer() },
            { self.ko_setupGradientLayer() },
            { self.ko_setupProgressMaskLayer() },
            { self.ko_setupPercentLabelView() }
        ]
        for step in setupSteps {
            step()
        }
    }
    
    private func ko_setupTrackLayer() {
        let layerInstance = CALayer()
        layerInstance.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
        ko_trackLayer = layerInstance
        layer.addSublayer(layerInstance)
    }
    
    private func ko_setupGradientLayer() {
        let gradient = CAGradientLayer()
        gradient.startPoint = CGPoint(x: 0, y: 0.5)
        gradient.endPoint = CGPoint(x: 1, y: 0.5)
        gradient.colors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        ko_gradientLayer = gradient
        layer.addSublayer(gradient)
    }
    
    private func ko_setupProgressMaskLayer() {
        let progressLayer = CAShapeLayer()
        progressLayer.fillColor = UIColor.clear.cgColor
        progressLayer.strokeColor = UIColor.black.cgColor
        progressLayer.lineCap = .round
        progressLayer.strokeStart = 0
        progressLayer.strokeEnd = 0
        ko_progressLayer = progressLayer
        ko_gradientLayer.mask = progressLayer
    }
    
    private func ko_setupPercentLabelView() {
        let label = UILabel()
        label.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        label.textColor = .white
        label.textAlignment = .center
        ko_percentLabel = label
        addSubview(label)
    }
    
    private func ko_refreshLayout() {
        let layoutBlocks: [() -> Void] = [
            { self.ko_layoutLayers() },
            { self.ko_layoutProgressPath() },
            { self.ko_updateDisplayForCurrentProgress() }
        ]
        for block in layoutBlocks {
            block()
        }
    }
    
    private func ko_layoutLayers() {
        let height = bounds.height
        let radius = height / 2
        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = radius
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds
    }
    
    private func ko_layoutProgressPath() {
        let height = bounds.height
        let radius = height / 2
        let path = ko_buildProgressPath(radius: radius)
        ko_progressLayer.path = path.cgPath
        ko_progressLayer.lineWidth = height
    }
    
    private func ko_updateDisplayForCurrentProgress() {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
    }
    
    /// 构建进度路径
    private func ko_buildProgressPath(radius: CGFloat) -> UIBezierPath {
        let path = UIBezierPath()
        let centerY = radius
        let start = CGPoint(x: radius, y: centerY)
        let end = CGPoint(x: bounds.width - radius, y: centerY)
        path.move(to: start)
        path.addLine(to: end)
        return path
    }
}
