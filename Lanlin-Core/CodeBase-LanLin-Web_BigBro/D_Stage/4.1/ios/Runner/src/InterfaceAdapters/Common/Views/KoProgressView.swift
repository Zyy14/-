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
        /* 原实现保留：
        let target = max(0, min(1, progress))
        if target < ko_currentProgress { return }
        ko_currentProgress = target
        CATransaction.begin()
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
        ko_progressLayer.strokeEnd = target
        ko_percentLabel.text = String(format: "%d%%", Int(target * 100))
        CATransaction.commit()
        */
        let target = max(0, min(1, progress))
        // 逻辑要求：新进度必须大于等于现有进度
        guard target >= ko_currentProgress else { return }
        ko_currentProgress = target

        let animConfig: [String: Any] = animated
            ? ["duration": 0.6, "cp": [0.2, 0.8, 0.2, 1.0] as [CGFloat], "fadeDuration": 0.25]
            : [:]

        ko_applyProgressTransaction(to: target, config: animConfig)
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        /* 原实现保留：
        backgroundColor = .clear
        ko_trackLayer = CALayer()
        ko_trackLayer.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
        layer.addSublayer(ko_trackLayer)
        ko_gradientLayer = CAGradientLayer()
        ko_gradientLayer.startPoint = CGPoint(x: 0, y: 0.5)
        ko_gradientLayer.endPoint = CGPoint(x: 1, y: 0.5)
        ko_gradientLayer.colors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        layer.addSublayer(ko_gradientLayer)
        ko_progressLayer = CAShapeLayer()
        ko_progressLayer.fillColor = UIColor.clear.cgColor
        ko_progressLayer.strokeColor = UIColor.black.cgColor
        ko_progressLayer.lineCap = .round
        ko_progressLayer.strokeStart = 0
        ko_progressLayer.strokeEnd = 0
        ko_gradientLayer.mask = ko_progressLayer
        ko_percentLabel = UILabel()
        ko_percentLabel.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        ko_percentLabel.textColor = .white
        ko_percentLabel.textAlignment = .center
        addSubview(ko_percentLabel)
        */
        backgroundColor = .clear

        // 1. 底色轨道
        ko_trackLayer = ko_buildTrackLayer()
        layer.addSublayer(ko_trackLayer)

        // 2. 渐变承载层
        ko_gradientLayer = ko_buildGradientLayer()
        layer.addSublayer(ko_gradientLayer)

        // 3. 进度遮罩 (关键重构)
        ko_progressLayer = ko_buildProgressMaskLayer()
        ko_gradientLayer.mask = ko_progressLayer

        // 4. 百分比标签
        ko_percentLabel = ko_buildPercentLabel()
        addSubview(ko_percentLabel)
    }
    
    private func ko_refreshLayout() {
        /* 原实现保留：
        let h = bounds.height
        let r = h / 2
        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = r
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds
        let path = UIBezierPath()
        path.move(to: CGPoint(x: r, y: r))
        path.addLine(to: CGPoint(x: bounds.width - r, y: r))
        ko_progressLayer.path = path.cgPath
        ko_progressLayer.lineWidth = h
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
        */
        let h = bounds.height
        let r = h / 2

        // 配置描边路径：居中横线，宽度等于 bounds.height
        // 这样 strokeEnd 的变化就是纯粹的横向涂抹，圆角由 lineCap 保持
        [ko_trackLayer, ko_gradientLayer, ko_percentLabel.layer].forEach { $0.frame = bounds }
        ko_trackLayer.cornerRadius = r

        ko_updateMaskPath(radius: r, height: h)

        // 保持当前进度显示
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
    }

    // MARK: - Layer Builders

    /// 构建轨道底层
    private func ko_buildTrackLayer() -> CALayer {
        let layer = CALayer()
        layer.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
        return layer
    }

    /// 构建水平渐变层
    private func ko_buildGradientLayer() -> CAGradientLayer {
        let grad = CAGradientLayer()
        grad.startPoint = CGPoint(x: 0, y: 0.5)
        grad.endPoint = CGPoint(x: 1, y: 0.5)
        grad.colors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        return grad
    }

    /// 构建遮罩用描边层
    private func ko_buildProgressMaskLayer() -> CAShapeLayer {
        let mask = CAShapeLayer()
        mask.fillColor = UIColor.clear.cgColor
        mask.strokeColor = UIColor.black.cgColor // 遮罩颜色不重要，Alpha有效即可
        mask.lineCap = .round // 关键：端点圆润
        mask.strokeStart = 0
        mask.strokeEnd = 0
        return mask
    }

    /// 构建百分比标签
    private func ko_buildPercentLabel() -> UILabel {
        let label = UILabel()
        label.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        label.textColor = .white
        label.textAlignment = .center
        return label
    }

    /// 更新遮罩路径与线宽
    private func ko_updateMaskPath(radius: CGFloat, height: CGFloat) {
        let path = UIBezierPath()
        path.move(to: CGPoint(x: radius, y: radius))
        path.addLine(to: CGPoint(x: bounds.width - radius, y: radius))
        ko_progressLayer.path = path.cgPath
        ko_progressLayer.lineWidth = height
    }

    /// 使用配置字典驱动 CATransaction 应用进度变化
    private func ko_applyProgressTransaction(to target: CGFloat, config: [String: Any]) {
        CATransaction.begin()
        if config.isEmpty {
            CATransaction.setDisableActions(true)
        } else {
            // 使用更自然的 spring 感或标准 easeOut
            let duration = config["duration"] as? Double ?? 0.6
            let cp = config["cp"] as? [CGFloat] ?? [0.2, 0.8, 0.2, 1.0]
            CATransaction.setAnimationDuration(duration)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: Float(cp[0]), Float(cp[1]), Float(cp[2]), Float(cp[3])))

            let fadeDuration = config["fadeDuration"] as? Double ?? 0.25
            let transition = CATransition()
            transition.duration = fadeDuration
            transition.type = .fade
            ko_percentLabel.layer.add(transition, forKey: nil)
        }
        // 核心：改变 strokeEnd 而非重绘 Path
        ko_progressLayer.strokeEnd = target
        ko_percentLabel.text = String(format: "%d%%", Int(target * 100))
        CATransaction.commit()
    }
}
