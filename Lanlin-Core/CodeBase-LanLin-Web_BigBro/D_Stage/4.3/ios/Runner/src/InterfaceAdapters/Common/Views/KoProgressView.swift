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
        ko_currentProgress = target

        // 动画配置策略表：animated 映射到对应的事务配置闭包
        let animationConfigurators: [Bool: () -> Void] = [
            true: { [weak self] in
                // 使用更自然的 spring 感或标准 easeOut
                CATransaction.setAnimationDuration(0.6)
                CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
                let transition = CATransition()
                transition.duration = 0.25
                transition.type = .fade
                self?.ko_percentLabel.layer.add(transition, forKey: nil)
            },
            false: {
                CATransaction.setDisableActions(true)
            }
        ]

        CATransaction.begin()
        animationConfigurators[animated]?()
        // 核心：改变 strokeEnd 而非重绘 Path
        ko_progressLayer.strokeEnd = target
        ko_percentLabel.text = String(format: "%d%%", Int(target * 100))
        CATransaction.commit()
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        backgroundColor = .clear

        // 声明式描述各图层的构建规格，按顺序驱动装配
        let layerSpecs: [(String, () -> Void)] = [
            ("track", { [weak self] in
                // 1. 底色轨道
                let track = CALayer()
                track.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
                self?.ko_trackLayer = track
                self?.layer.addSublayer(track)
            }),
            ("gradient", { [weak self] in
                // 2. 渐变承载层
                let gradient = CAGradientLayer()
                gradient.startPoint = CGPoint(x: 0, y: 0.5)
                gradient.endPoint = CGPoint(x: 1, y: 0.5)
                gradient.colors = [
                    UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
                    UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
                ]
                self?.ko_gradientLayer = gradient
                self?.layer.addSublayer(gradient)
            }),
            ("mask", { [weak self] in
                // 3. 进度遮罩 (关键重构)
                let shape = CAShapeLayer()
                shape.fillColor = UIColor.clear.cgColor
                shape.strokeColor = UIColor.black.cgColor // 遮罩颜色不重要，Alpha有效即可
                shape.lineCap = .round // 关键：端点圆润
                shape.strokeStart = 0
                shape.strokeEnd = 0
                self?.ko_progressLayer = shape
                self?.ko_gradientLayer.mask = shape
            }),
            ("label", { [weak self] in
                // 4. 百分比标签
                let label = UILabel()
                label.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
                label.textColor = .white
                label.textAlignment = .center
                self?.ko_percentLabel = label
                self?.addSubview(label)
            })
        ]

        layerSpecs.forEach { $0.1() }
    }
    
    private func ko_refreshLayout() {
        let h = bounds.height
        let r = h / 2

        // 声明式配置：将每个图层的 frame/属性更新描述为键值对驱动
        ko_applyFrames(radius: r, height: h)
        ko_applyStrokePath(radius: r, height: h)
        ko_syncProgressState()
    }

    /// 同步各图层的 frame 和圆角
    private func ko_applyFrames(radius: CGFloat, height: CGFloat) {
        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = radius
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds
    }

    /// 配置描边路径：居中横线，宽度等于 bounds.height
    /// 这样 strokeEnd 的变化就是纯粹的横向涂抹，圆角由 lineCap 保持
    private func ko_applyStrokePath(radius: CGFloat, height: CGFloat) {
        let path = UIBezierPath()
        path.move(to: CGPoint(x: radius, y: radius))
        path.addLine(to: CGPoint(x: bounds.width - radius, y: radius))
        ko_progressLayer.path = path.cgPath
        ko_progressLayer.lineWidth = height
    }

    /// 保持当前进度显示（无动画同步）
    private func ko_syncProgressState() {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
    }
}
