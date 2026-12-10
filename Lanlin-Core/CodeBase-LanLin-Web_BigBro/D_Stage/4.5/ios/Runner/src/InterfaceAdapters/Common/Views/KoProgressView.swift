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
        let target = max(0, min(1, progress))
        // 逻辑要求：新进度必须大于等于现有进度
        guard target >= ko_currentProgress else { return }
        let snapshot = KoProgressSnapshot(from: ko_currentProgress, to: target)
        ko_currentProgress = snapshot.target
        ko_applySnapshot(snapshot, animated: animated)
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        backgroundColor = .clear
        let context = KoLayerBuildContext()
        ko_trackLayer = context.ko_buildTrackLayer()
        ko_gradientLayer = context.ko_buildGradientLayer()
        ko_progressLayer = context.ko_buildProgressLayer()
        ko_gradientLayer.mask = ko_progressLayer
        layer.addSublayer(ko_trackLayer)
        layer.addSublayer(ko_gradientLayer)
        ko_percentLabel = context.ko_buildPercentLabel()
        addSubview(ko_percentLabel)
    }
    
    private func ko_refreshLayout() {
        let geometry = KoLayoutGeometry(bounds: bounds)
        ko_applyGeometry(geometry)
        let snapshot = KoProgressSnapshot(from: ko_currentProgress, to: ko_currentProgress)
        // 保持当前进度显示
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = snapshot.target
        ko_percentLabel.text = snapshot.labelText
        CATransaction.commit()
    }
    
    /// 将几何参数应用到各图层
    private func ko_applyGeometry(_ geometry: KoLayoutGeometry) {
        ko_trackLayer.frame = geometry.fullFrame
        ko_trackLayer.cornerRadius = geometry.radius
        ko_gradientLayer.frame = geometry.fullFrame
        ko_percentLabel.frame = geometry.fullFrame
        ko_progressLayer.path = geometry.strokePath.cgPath
        // 配置描边路径：居中横线，宽度等于 bounds.height
        // 这样 strokeEnd 的变化就是纯粹的横向涂抹，圆角由 lineCap 保持
        ko_progressLayer.lineWidth = geometry.lineWidth
    }
    
    /// 将进度快照渲染到图层，动画由 animated 控制
    private func ko_applySnapshot(_ snapshot: KoProgressSnapshot, animated: Bool) {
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
        ko_progressLayer.strokeEnd = snapshot.target
        ko_percentLabel.text = snapshot.labelText
        CATransaction.commit()
    }
}

// MARK: - KoProgressSnapshot

/// 封装一次进度更新的上下文数据
private struct KoProgressSnapshot {
    let origin: CGFloat
    let target: CGFloat
    
    init(from origin: CGFloat, to target: CGFloat) {
        self.origin = origin
        self.target = target
    }
    
    var labelText: String {
        return String(format: "%d%%", Int(target * 100))
    }
}

// MARK: - KoLayoutGeometry

/// 封装布局计算结果，作为中间值在方法间传递
private struct KoLayoutGeometry {
    let fullFrame: CGRect
    let radius: CGFloat
    let lineWidth: CGFloat
    let strokePath: UIBezierPath
    
    init(bounds: CGRect) {
        fullFrame = bounds
        let h = bounds.height
        let r = h / 2
        radius = r
        lineWidth = h
        let path = UIBezierPath()
        path.move(to: CGPoint(x: r, y: r))
        path.addLine(to: CGPoint(x: bounds.width - r, y: r))
        strokePath = path
    }
}

// MARK: - KoLayerBuildContext

/// 图层建造上下文，负责构建并返回各独立图层
private struct KoLayerBuildContext {
    
    func ko_buildTrackLayer() -> CALayer {
        let layer = CALayer()
        // 1. 底色轨道
        layer.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
        return layer
    }
    
    func ko_buildGradientLayer() -> CAGradientLayer {
        let layer = CAGradientLayer()
        // 2. 渐变承载层
        layer.startPoint = CGPoint(x: 0, y: 0.5)
        layer.endPoint = CGPoint(x: 1, y: 0.5)
        layer.colors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        return layer
    }
    
    func ko_buildProgressLayer() -> CAShapeLayer {
        let layer = CAShapeLayer()
        // 3. 进度遮罩 (关键重构)
        layer.fillColor = UIColor.clear.cgColor
        layer.strokeColor = UIColor.black.cgColor // 遮罩颜色不重要，Alpha有效即可
        layer.lineCap = .round // 关键：端点圆润
        layer.strokeStart = 0
        layer.strokeEnd = 0
        return layer
    }
    
    func ko_buildPercentLabel() -> UILabel {
        let label = UILabel()
        // 4. 百分比标签
        label.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        label.textColor = .white
        label.textAlignment = .center
        return label
    }
}
