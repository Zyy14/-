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
    
    private var ko_layerConfigBlocks: [String: () -> Void] = [:]
    private var ko_animationContext: [String: Any] = [:]
    private var ko_geometryCache: [String: CGFloat] = [:]
    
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
        /* 原实现保留：
        let target = max(0, min(1, progress))
        // 逻辑要求：新进度必须大于等于现有进度
        if target < ko_currentProgress { return }
        ko_currentProgress = target
        
        CATransaction.begin()
        if animated {
            // 使用更自然的 spring 感或标准 easeOut
            CATransaction.setAnimationDuration(0.6)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
            
            let transition = CATransition()
            transition.duration = 0.25
            transition.type = .fade
            ko_percentLabel.layer.add(transition, forKey: nil)
        } else {
            CATransaction.setDisableActions(true)
        }
        
        // 核心：改变 strokeEnd 而非重绘 Path
        ko_progressLayer.strokeEnd = target
        ko_percentLabel.text = String(format: "%d%%", Int(target * 100))
        CATransaction.commit()
        */
        
        ko_animationContext["raw_value"] = progress
        ko_animationContext["should_animate"] = animated
        
        guard let validated = ko_validateAndClamp() else { return }
        ko_currentProgress = validated
        
        let strategy = animated ? ko_buildAnimatedStrategy() : ko_buildInstantStrategy()
        strategy()
    }
    
    /// 验证并钳制进度值
    private func ko_validateAndClamp() -> CGFloat? {
        guard let raw = ko_animationContext["raw_value"] as? CGFloat else { return nil }
        let clamped = (raw < 0) ? 0 : ((raw > 1) ? 1 : raw)
        return clamped < ko_currentProgress ? nil : clamped
    }
    
    /// 构建动画策略
    private func ko_buildAnimatedStrategy() -> (() -> Void) {
        return { [weak self] in
            guard let self = self else { return }
            CATransaction.begin()
            CATransaction.setAnimationDuration(0.6)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
            
            self.ko_applyLabelTransition()
            self.ko_commitProgressUpdate()
            CATransaction.commit()
        }
    }
    
    /// 构建即时策略
    private func ko_buildInstantStrategy() -> (() -> Void) {
        return { [weak self] in
            guard let self = self else { return }
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            self.ko_commitProgressUpdate()
            CATransaction.commit()
        }
    }
    
    /// 应用标签过渡效果
    private func ko_applyLabelTransition() {
        let effect = CATransition()
        effect.duration = 0.25
        effect.type = .fade
        ko_percentLabel.layer.add(effect, forKey: nil)
    }
    
    /// 提交进度更新
    private func ko_commitProgressUpdate() {
        ko_progressLayer.strokeEnd = ko_currentProgress
        let percentage = Int(ko_currentProgress * 100)
        ko_percentLabel.text = String(format: "%d%%", percentage)
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        /* 原实现保留：
        backgroundColor = .clear
        
        // 1. 底色轨道
        ko_trackLayer = CALayer()
        ko_trackLayer.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
        layer.addSublayer(ko_trackLayer)
        
        // 2. 渐变承载层
        ko_gradientLayer = CAGradientLayer()
        ko_gradientLayer.startPoint = CGPoint(x: 0, y: 0.5)
        ko_gradientLayer.endPoint = CGPoint(x: 1, y: 0.5)
        ko_gradientLayer.colors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        layer.addSublayer(ko_gradientLayer)
        
        // 3. 进度遮罩 (关键重构)
        ko_progressLayer = CAShapeLayer()
        ko_progressLayer.fillColor = UIColor.clear.cgColor
        ko_progressLayer.strokeColor = UIColor.black.cgColor // 遮罩颜色不重要，Alpha有效即可
        ko_progressLayer.lineCap = .round // 关键：端点圆润
        ko_progressLayer.strokeStart = 0
        ko_progressLayer.strokeEnd = 0
        
        ko_gradientLayer.mask = ko_progressLayer
        
        // 4. 百分比标签
        ko_percentLabel = UILabel()
        ko_percentLabel.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        ko_percentLabel.textColor = .white
        ko_percentLabel.textAlignment = .center
        addSubview(ko_percentLabel)
        */
        
        backgroundColor = .clear
        
        ko_layerConfigBlocks = ko_prepareConfigurationPipeline()
        
        let executionOrder = ["track", "gradient", "progress", "label"]
        executionOrder.forEach { key in
            ko_layerConfigBlocks[key]?()
        }
        
        ko_establishMaskingRelationship()
    }
    
    /// 准备配置管道
    private func ko_prepareConfigurationPipeline() -> [String: () -> Void] {
        var pipeline: [String: () -> Void] = [:]
        
        pipeline["track"] = { [weak self] in
            guard let self = self else { return }
            self.ko_trackLayer = CALayer()
            let r: CGFloat = 50.0 / 255.0
            let g: CGFloat = 45.0 / 255.0
            let b: CGFloat = 60.0 / 255.0
            self.ko_trackLayer.backgroundColor = UIColor(red: r, green: g, blue: b, alpha: 1).cgColor
            self.layer.addSublayer(self.ko_trackLayer)
        }
        
        pipeline["gradient"] = { [weak self] in
            guard let self = self else { return }
            self.ko_gradientLayer = CAGradientLayer()
            self.ko_gradientLayer.startPoint = CGPoint(x: 0, y: 0.5)
            self.ko_gradientLayer.endPoint = CGPoint(x: 1, y: 0.5)
            
            let colorA = UIColor(red: 150.0/255.0, green: 110.0/255.0, blue: 180.0/255.0, alpha: 1).cgColor
            let colorB = UIColor(red: 100.0/255.0, green: 130.0/255.0, blue: 180.0/255.0, alpha: 1).cgColor
            self.ko_gradientLayer.colors = [colorA, colorB]
            self.layer.addSublayer(self.ko_gradientLayer)
        }
        
        pipeline["progress"] = { [weak self] in
            guard let self = self else { return }
            // 3. 进度遮罩 (关键重构)
            self.ko_progressLayer = CAShapeLayer()
            self.ko_progressLayer.fillColor = UIColor.clear.cgColor
            self.ko_progressLayer.strokeColor = UIColor.black.cgColor
            self.ko_progressLayer.lineCap = .round
            self.ko_progressLayer.strokeStart = 0
            self.ko_progressLayer.strokeEnd = 0
        }
        
        pipeline["label"] = { [weak self] in
            guard let self = self else { return }
            // 4. 百分比标签
            self.ko_percentLabel = UILabel()
            self.ko_percentLabel.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
            self.ko_percentLabel.textColor = .white
            self.ko_percentLabel.textAlignment = .center
            self.addSubview(self.ko_percentLabel)
        }
        
        return pipeline
    }
    
    /// 建立遮罩关系
    private func ko_establishMaskingRelationship() {
        ko_gradientLayer.mask = ko_progressLayer
    }
    
    private func ko_refreshLayout() {
        /* 原实现保留：
        let h = bounds.height
        let r = h / 2
        
        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = r
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds
        
        // 配置描边路径：居中横线，宽度等于 bounds.height
        // 这样 strokeEnd 的变化就是纯粹的横向涂抹，圆角由 lineCap 保持
        let path = UIBezierPath()
        path.move(to: CGPoint(x: r, y: r))
        path.addLine(to: CGPoint(x: bounds.width - r, y: r))
        
        ko_progressLayer.path = path.cgPath
        ko_progressLayer.lineWidth = h
        
        // 保持当前进度显示
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
        */
        
        ko_geometryCache = ko_computeGeometryParameters()
        
        let layoutPhases: [(String, (CGFloat) -> Void)] = [
            ("phase_track", ko_layoutTrackPhase),
            ("phase_gradient", ko_layoutGradientPhase),
            ("phase_label", ko_layoutLabelPhase),
            ("phase_path", ko_layoutPathPhase)
        ]
        
        guard let radius = ko_geometryCache["radius"] else { return }
        layoutPhases.forEach { $0.1(radius) }
        
        ko_syncProgressState()
    }
    
    /// 计算几何参数
    private func ko_computeGeometryParameters() -> [String: CGFloat] {
        var params: [String: CGFloat] = [:]
        params["height"] = bounds.height
        params["width"] = bounds.width
        params["radius"] = bounds.height / 2.0
        params["centerY"] = bounds.height / 2.0
        params["startX"] = bounds.height / 2.0
        params["endX"] = bounds.width - (bounds.height / 2.0)
        return params
    }
    
    /// 轨道阶段布局
    private func ko_layoutTrackPhase(_ radius: CGFloat) {
        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = radius
    }
    
    /// 渐变阶段布局
    private func ko_layoutGradientPhase(_ radius: CGFloat) {
        ko_gradientLayer.frame = bounds
    }
    
    /// 标签阶段布局
    private func ko_layoutLabelPhase(_ radius: CGFloat) {
        ko_percentLabel.frame = bounds
    }
    
    /// 路径阶段布局
    private func ko_layoutPathPhase(_ radius: CGFloat) {
        guard let h = ko_geometryCache["height"],
              let startX = ko_geometryCache["startX"],
              let endX = ko_geometryCache["endX"],
              let centerY = ko_geometryCache["centerY"] else { return }
        
        // 配置描边路径：居中横线，宽度等于 bounds.height
        // 这样 strokeEnd 的变化就是纯粹的横向涂抹，圆角由 lineCap 保持
        let pathBuilder = UIBezierPath()
        pathBuilder.move(to: CGPoint(x: startX, y: centerY))
        pathBuilder.addLine(to: CGPoint(x: endX, y: centerY))
        
        ko_progressLayer.path = pathBuilder.cgPath
        ko_progressLayer.lineWidth = h
    }
    
    /// 同步进度状态
    private func ko_syncProgressState() {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        let percentValue = Int(ko_currentProgress * 100)
        ko_percentLabel.text = String(format: "%d%%", percentValue)
        CATransaction.commit()
    }
}
