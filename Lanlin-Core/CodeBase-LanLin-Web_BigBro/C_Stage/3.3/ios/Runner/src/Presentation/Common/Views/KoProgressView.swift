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
    private var ko_layerConfigurator: KoProgressLayerConfigurator?
    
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
        let clamped = min(max(progress, 0), 1)
        // 逻辑要求：新进度必须大于等于现有进度
        guard clamped >= ko_currentProgress else { return }
        ko_currentProgress = clamped

        let ops: [String: () -> Void] = [
            "withAnim": { [weak self] in
                guard let self = self else { return }
                // 使用更自然的 spring 感或标准 easeOut
                CATransaction.setAnimationDuration(0.6)
                CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
                let fade = CATransition()
                fade.duration = 0.25
                fade.type = .fade
                self.ko_percentLabel.layer.add(fade, forKey: nil)
            },
            "noAnim": {
                CATransaction.setDisableActions(true)
            }
        ]

        CATransaction.begin()
        let picked = animated ? "withAnim" : "noAnim"
        ops[picked]?()
        // 核心：改变 strokeEnd 而非重绘 Path
        ko_applyStrokeAndLabel(clamped)
        CATransaction.commit()
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        backgroundColor = .clear
        let configurator = KoProgressLayerConfigurator()
        ko_layerConfigurator = configurator

        // 1. 底色轨道
        ko_trackLayer = configurator.ko_makeTrackLayer()
        layer.addSublayer(ko_trackLayer)

        // 2. 渐变承载层
        ko_gradientLayer = configurator.ko_makeGradientLayer()
        layer.addSublayer(ko_gradientLayer)

        // 3. 进度遮罩
        ko_progressLayer = configurator.ko_makeMaskShape()
        ko_gradientLayer.mask = ko_progressLayer

        // 4. 百分比标签
        ko_percentLabel = configurator.ko_makePercentLabel()
        addSubview(ko_percentLabel)
    }
    
    private func ko_refreshLayout() {
        let rect = bounds
        let halfH = rect.height / 2

        [ko_trackLayer, ko_gradientLayer].compactMap({ $0 }).forEach { sub in
            sub.frame = rect
        }
        ko_trackLayer.cornerRadius = halfH
        ko_percentLabel.frame = rect

        // 配置描边路径：居中横线，宽度等于 bounds.height
        // 这样 strokeEnd 的变化就是纯粹的横向涂抹，圆角由 lineCap 保持
        ko_progressLayer.path = ko_buildStrokePath(rect).cgPath
        ko_progressLayer.lineWidth = rect.height

        // 保持当前进度显示
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_applyStrokeAndLabel(ko_currentProgress)
        CATransaction.commit()
    }

    /// 构建描边路径
    private func ko_buildStrokePath(_ rect: CGRect) -> UIBezierPath {
        let r = rect.height / 2
        let line = UIBezierPath()
        line.move(to: CGPoint(x: r, y: r))
        line.addLine(to: CGPoint(x: rect.width - r, y: r))
        return line
    }

    /// 同步更新描边进度和百分比文字
    private func ko_applyStrokeAndLabel(_ value: CGFloat) {
        ko_progressLayer.strokeEnd = value
        ko_percentLabel.text = String(format: "%d%%", Int(value * 100))
    }
}

/// 进度条图层工厂，集中管理各子层的创建配置
class KoProgressLayerConfigurator {

    /// 创建底色轨道层
    func ko_makeTrackLayer() -> CALayer {
        let track = CALayer()
        track.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
        return track
    }

    /// 创建渐变填充层
    func ko_makeGradientLayer() -> CAGradientLayer {
        let grad = CAGradientLayer()
        grad.startPoint = CGPoint(x: 0, y: 0.5)
        grad.endPoint = CGPoint(x: 1, y: 0.5)
        let colorPairs: [(CGFloat, CGFloat, CGFloat)] = [
            (150, 110, 180),
            (100, 130, 180)
        ]
        grad.colors = colorPairs.map { c in
            UIColor(red: c.0 / 255, green: c.1 / 255, blue: c.2 / 255, alpha: 1).cgColor
        }
        return grad
    }

    /// 创建进度遮罩形状层
    func ko_makeMaskShape() -> CAShapeLayer {
        let shape = CAShapeLayer()
        shape.fillColor = UIColor.clear.cgColor
        shape.strokeColor = UIColor.black.cgColor
        shape.lineCap = .round
        shape.strokeStart = 0
        shape.strokeEnd = 0
        return shape
    }

    /// 创建百分比标签
    func ko_makePercentLabel() -> UILabel {
        let lbl = UILabel()
        lbl.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        lbl.textColor = .white
        lbl.textAlignment = .center
        return lbl
    }
}
