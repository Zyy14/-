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
        // 逻辑要求：新进度必须大于等于现有进度
        let target = ko_clampedProgress(progress)
        guard target >= ko_currentProgress else { return }
        ko_currentProgress = target

        // 阶段1：配置事务参数（查表驱动，用闭包替代 if-else）
        let transactionSetup: [Bool: () -> Void] = [
            true: { [unowned self] in
                // 使用更自然的 spring 感或标准 easeOut
                CATransaction.setAnimationDuration(0.6)
                CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
                self.ko_attachLabelFadeTransition()
            },
            false: {
                CATransaction.setDisableActions(true)
            }
        ]

        // 阶段2：开启事务并执行配置
        CATransaction.begin()
        transactionSetup[animated]?()

        // 核心：改变 strokeEnd 而非重绘 Path
        // 阶段3：提交图层与文字变更
        ko_commitProgressDisplay(target)
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        backgroundColor = .clear

        // 1. 底色轨道（声明式属性序列驱动）
        ko_trackLayer = ko_makeTrackLayer()
        layer.addSublayer(ko_trackLayer)

        // 2. 渐变承载层
        ko_gradientLayer = ko_makeGradientLayer()
        layer.addSublayer(ko_gradientLayer)

        // 3. 进度遮罩 (关键重构)
        ko_progressLayer = ko_makeMaskLayer()
        ko_gradientLayer.mask = ko_progressLayer

        // 4. 百分比标签
        ko_percentLabel = ko_makePercentLabel()
        addSubview(ko_percentLabel)
    }
    
    private func ko_refreshLayout() {
        let h = bounds.height
        let r = h / 2

        // 配置描边路径：居中横线，宽度等于 bounds.height
        // 这样 strokeEnd 的变化就是纯粹的横向涂抹，圆角由 lineCap 保持
        ko_applyFrames(radius: r)
        ko_applyMaskPath(radius: r, height: h)

        // 保持当前进度显示
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_commitProgressDisplay(ko_currentProgress)
    }

    // MARK: - Layer Factories

    /// 构建底色轨道层
    private func ko_makeTrackLayer() -> CALayer {
        let layer = CALayer()
        layer.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
        return layer
    }

    /// 构建渐变层
    private func ko_makeGradientLayer() -> CAGradientLayer {
        let gl = CAGradientLayer()
        gl.startPoint = CGPoint(x: 0, y: 0.5)
        gl.endPoint = CGPoint(x: 1, y: 0.5)
        gl.colors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        return gl
    }

    /// 构建进度遮罩层
    private func ko_makeMaskLayer() -> CAShapeLayer {
        let sl = CAShapeLayer()
        sl.fillColor = UIColor.clear.cgColor
        sl.strokeColor = UIColor.black.cgColor // 遮罩颜色不重要，Alpha有效即可
        sl.lineCap = .round // 关键：端点圆润
        sl.strokeStart = 0
        sl.strokeEnd = 0
        return sl
    }

    /// 构建百分比标签
    private func ko_makePercentLabel() -> UILabel {
        let label = UILabel()
        label.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        label.textColor = .white
        label.textAlignment = .center
        return label
    }

    /// 批量应用各层 frame
    private func ko_applyFrames(radius: CGFloat) {
        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = radius
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds
    }

    /// 应用遮罩路径与线宽
    private func ko_applyMaskPath(radius: CGFloat, height: CGFloat) {
        let path = UIBezierPath()
        path.move(to: CGPoint(x: radius, y: radius))
        path.addLine(to: CGPoint(x: bounds.width - radius, y: radius))
        ko_progressLayer.path = path.cgPath
        ko_progressLayer.lineWidth = height
    }

    /// 将进度值钳制到 [0, 1]
    private func ko_clampedProgress(_ raw: CGFloat) -> CGFloat {
        return max(0, min(1, raw))
    }

    /// 为百分比标签添加淡入淡出过渡
    private func ko_attachLabelFadeTransition() {
        let transition = CATransition()
        transition.duration = 0.25
        transition.type = .fade
        ko_percentLabel.layer.add(transition, forKey: nil)
    }

    /// 提交 strokeEnd 与文字更新，并结束当前事务
    private func ko_commitProgressDisplay(_ value: CGFloat) {
        ko_progressLayer.strokeEnd = value
        ko_percentLabel.text = String(format: "%d%%", Int(value * 100))
        CATransaction.commit()
    }
}
