//
//  KoProgressView.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 图层配置器 - 封装图层创建和配置逻辑
fileprivate class KoLayerConfigurator {
    
    /// 创建轨道图层
    func ko_createTrackLayer() -> CALayer {
        let trackLayer = CALayer()
        let redComponent: CGFloat = 50/255
        let greenComponent: CGFloat = 45/255
        let blueComponent: CGFloat = 60/255
        let trackColor = UIColor(red: redComponent, green: greenComponent, blue: blueComponent, alpha: 1)
        trackLayer.backgroundColor = trackColor.cgColor
        return trackLayer
    }
    
    /// 创建渐变图层
    func ko_createGradientLayer() -> CAGradientLayer {
        let gradientLayer = CAGradientLayer()
        gradientLayer.startPoint = CGPoint(x: 0, y: 0.5)
        gradientLayer.endPoint = CGPoint(x: 1, y: 0.5)
        
        let startColorComponents: [CGFloat] = [150/255, 110/255, 180/255]
        let endColorComponents: [CGFloat] = [100/255, 130/255, 180/255]
        let startColor = UIColor(red: startColorComponents[0], green: startColorComponents[1], blue: startColorComponents[2], alpha: 1)
        let endColor = UIColor(red: endColorComponents[0], green: endColorComponents[1], blue: endColorComponents[2], alpha: 1)
        
        gradientLayer.colors = [startColor.cgColor, endColor.cgColor]
        return gradientLayer
    }
    
    /// 创建进度遮罩图层
    func ko_createProgressMaskLayer() -> CAShapeLayer {
        let shapeLayer = CAShapeLayer()
        shapeLayer.fillColor = UIColor.clear.cgColor
        shapeLayer.strokeColor = UIColor.black.cgColor
        shapeLayer.lineCap = .round
        shapeLayer.strokeStart = 0
        shapeLayer.strokeEnd = 0
        return shapeLayer
    }
    
    /// 创建百分比标签
    func ko_createPercentLabel() -> UILabel {
        let label = UILabel()
        label.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        label.textColor = .white
        label.textAlignment = .center
        return label
    }
}

/// 进度条视图
public final class KoProgressView: UIView {
    
    private var ko_trackLayer: CALayer!
    private var ko_progressLayer: CAShapeLayer!
    private var ko_gradientLayer: CAGradientLayer!
    private var ko_percentLabel: UILabel!
    private var ko_currentProgress: CGFloat = 0
    
    private lazy var ko_layerConfigurator: KoLayerConfigurator = {
        return KoLayerConfigurator()
    }()
    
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
        
        let validatedProgress = ko_validateAndClampProgress(progress)
        guard ko_shouldUpdateProgress(validatedProgress) else {
            return
        }
        ko_currentProgress = validatedProgress
        
        ko_performProgressUpdate(validatedProgress, animated: animated)
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        
        backgroundColor = .clear
        
        let configurator = ko_layerConfigurator
        
        ko_trackLayer = configurator.ko_createTrackLayer()
        layer.addSublayer(ko_trackLayer)
        
        ko_gradientLayer = configurator.ko_createGradientLayer()
        layer.addSublayer(ko_gradientLayer)
        
        ko_progressLayer = configurator.ko_createProgressMaskLayer()
        ko_gradientLayer.mask = ko_progressLayer
        
        ko_percentLabel = configurator.ko_createPercentLabel()
        addSubview(ko_percentLabel)
    }
    
    private func ko_refreshLayout() {
        
        let layoutMetrics = ko_calculateLayoutMetrics()
        
        ko_applyFramesToLayers(layoutMetrics)
        ko_configureProgressPath(layoutMetrics)
        ko_syncCurrentProgressDisplay()
    }
    
    /// 验证并限制进度值到有效范围
    private func ko_validateAndClampProgress(_ progress: CGFloat) -> CGFloat {
        let lowerBound: CGFloat = 0
        let upperBound: CGFloat = 1
        var clampedValue = progress
        if clampedValue < lowerBound {
            clampedValue = lowerBound
        }
        if clampedValue > upperBound {
            clampedValue = upperBound
        }
        return clampedValue
    }
    
    /// 检查是否应该更新进度
    private func ko_shouldUpdateProgress(_ newProgress: CGFloat) -> Bool {
        let isProgressIncreasing = newProgress >= ko_currentProgress
        return isProgressIncreasing
    }
    
    /// 执行进度更新
    private func ko_performProgressUpdate(_ targetProgress: CGFloat, animated: Bool) {
        CATransaction.begin()
        
        let configureAnimation: (Bool) -> Void = { [weak self] shouldAnimate in
            guard let self = self else { return }
            switch shouldAnimate {
            case true:
                CATransaction.setAnimationDuration(0.6)
                CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
                let fadeTransition = CATransition()
                fadeTransition.duration = 0.25
                fadeTransition.type = .fade
                self.ko_percentLabel.layer.add(fadeTransition, forKey: nil)
            case false:
                CATransaction.setDisableActions(true)
            }
        }
        configureAnimation(animated)
        
        ko_progressLayer.strokeEnd = targetProgress
        let percentValue = Int(targetProgress * 100)
        ko_percentLabel.text = String(format: "%d%%", percentValue)
        
        CATransaction.commit()
    }
    
    /// 计算布局度量值
    private func ko_calculateLayoutMetrics() -> [String: CGFloat] {
        var metrics: [String: CGFloat] = [:]
        metrics["height"] = bounds.height
        metrics["width"] = bounds.width
        metrics["radius"] = bounds.height / 2
        return metrics
    }
    
    /// 应用 frame 到各图层
    private func ko_applyFramesToLayers(_ metrics: [String: CGFloat]) {
        guard let radius = metrics["radius"] else { return }
        
        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = radius
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds
    }
    
    /// 配置进度路径
    private func ko_configureProgressPath(_ metrics: [String: CGFloat]) {
        guard let height = metrics["height"], let width = metrics["width"], let radius = metrics["radius"] else { return }
        
        let pathBuilder: () -> UIBezierPath = {
            let bezierPath = UIBezierPath()
            let startPoint = CGPoint(x: radius, y: radius)
            let endPoint = CGPoint(x: width - radius, y: radius)
            bezierPath.move(to: startPoint)
            bezierPath.addLine(to: endPoint)
            return bezierPath
        }
        
        let progressPath = pathBuilder()
        ko_progressLayer.path = progressPath.cgPath
        ko_progressLayer.lineWidth = height
    }
    
    /// 同步当前进度显示
    private func ko_syncCurrentProgressDisplay() {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        let displayPercent = Int(ko_currentProgress * 100)
        ko_percentLabel.text = String(format: "%d%%", displayPercent)
        CATransaction.commit()
    }
}
