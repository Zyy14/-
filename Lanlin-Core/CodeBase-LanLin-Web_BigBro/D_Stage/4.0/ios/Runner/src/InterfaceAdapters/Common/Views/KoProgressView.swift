//
//  KoProgressView.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

// MARK: - 外观配置

/// Web 壳等场景使用的横向进度条外观配置（引用类型）；自定义配色请 `init` 新实例。
public final class KoProgressViewAppearance {

    public let ko_trackColor: UIColor
    public let ko_gradientColors: [UIColor]
    public let ko_labelFont: UIFont
    public let ko_labelColor: UIColor
    public let ko_showsPercentage: Bool
    /// 供 Auto Layout `intrinsicContentSize` 与布局参考高度。
    public let ko_preferredBarHeight: CGFloat
    /// 预留字段：当前布局与早期版一致，为全宽条 + 居中百分比，此项不参与排版。
    public let ko_labelTrailingReserve: CGFloat

    public init(
        trackColor: UIColor,
        gradientColors: [UIColor],
        labelFont: UIFont,
        labelColor: UIColor,
        showsPercentage: Bool,
        preferredBarHeight: CGFloat,
        labelTrailingReserve: CGFloat
    ) {
        self.ko_trackColor = trackColor
        self.ko_gradientColors = gradientColors
        self.ko_labelFont = labelFont
        self.ko_labelColor = labelColor
        self.ko_showsPercentage = showsPercentage
        self.ko_preferredBarHeight = preferredBarHeight
        self.ko_labelTrailingReserve = labelTrailingReserve
    }

    /// 与原先默认配色一致；每次调用返回新对象，避免多处共享同一实例被改写。
    public static func ko_defaultAppearance() -> KoProgressViewAppearance {
        KoProgressViewAppearance(
            trackColor: UIColor(red: 50 / 255, green: 45 / 255, blue: 60 / 255, alpha: 1),
            gradientColors: [
                UIColor(red: 150 / 255, green: 110 / 255, blue: 180 / 255, alpha: 1),
                UIColor(red: 100 / 255, green: 130 / 255, blue: 180 / 255, alpha: 1)
            ],
            labelFont: .monospacedDigitSystemFont(ofSize: 16, weight: .bold),
            labelColor: .white,
            showsPercentage: true,
            preferredBarHeight: 30,
            labelTrailingReserve: 0
        )
    }
}

// MARK: - 视图

/// 圆角横条 + 渐变进度，百分比叠在条上**居中**（与改版前视觉一致）。
public final class KoProgressView: UIView {

    private let ko_appearance: KoProgressViewAppearance

    private let ko_trackLayer = CALayer()
    private let ko_gradientLayer = CAGradientLayer()
    private let ko_progressMask = CAShapeLayer()
    private let ko_percentLabel = UILabel()

    private var ko_displayedProgress: CGFloat = 0

    // MARK: - Init

    public init(frame: CGRect, appearance: KoProgressViewAppearance? = nil) {
        self.ko_appearance = appearance ?? KoProgressViewAppearance.ko_defaultAppearance()
        super.init(frame: frame)
        isAccessibilityElement = true
        accessibilityTraits.insert(.updatesFrequently)
        ko_installHierarchy()
    }

    required init?(coder: NSCoder) {
        self.ko_appearance = KoProgressViewAppearance.ko_defaultAppearance()
        super.init(coder: coder)
        isAccessibilityElement = true
        accessibilityTraits.insert(.updatesFrequently)
        ko_installHierarchy()
    }

    public override var intrinsicContentSize: CGSize {
        CGSize(width: UIView.noIntrinsicMetric, height: ko_appearance.ko_preferredBarHeight)
    }

    public override func layoutSubviews() {
        super.layoutSubviews()
        ko_applyGeometry()
    }

    public override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        ko_applyColors()
    }

    // MARK: - Public

    /// 设置进度，`progress` 会钳制到 `0...1`，允许回退以匹配 WebKit 新导航。
    public func ko_setProgress(progress: CGFloat, animated: Bool = true) {
        let target = max(0, min(1, progress))
        
        if target <= ko_displayedProgress {
            return
        }
        
        ko_displayedProgress = target

        if animated {
            let anim = CABasicAnimation(keyPath: "strokeEnd")
            anim.fromValue = ko_progressMask.presentation()?.strokeEnd ?? ko_progressMask.strokeEnd
            anim.toValue = target
            anim.duration = 0.28
            anim.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            ko_progressMask.add(anim, forKey: "KoProgressView.strokeEnd")
        } else {
            ko_progressMask.removeAnimation(forKey: "KoProgressView.strokeEnd")
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            ko_progressMask.strokeEnd = target
            CATransaction.commit()
        }

        ko_progressMask.strokeEnd = target

        let text = ko_appearance.ko_showsPercentage ? String(format: "%d%%", Int(round(target * 100))) : ""
        if animated, ko_appearance.ko_showsPercentage {
            UIView.transition(with: ko_percentLabel, duration: 0.18, options: .transitionCrossDissolve) {
                self.ko_percentLabel.text = text
            }
        } else {
            ko_percentLabel.text = text
        }

        accessibilityValue = text.isEmpty ? String(Int(round(target * 100))) + " percent" : text
    }

    /// 立即归零（如新导航开始时可由外部调用；当前 Web 壳依赖 KVO 自然回拨，此处备用）。
    public func ko_reset(animated: Bool = false) {
        ko_setProgress(progress: 0, animated: animated)
    }

    // MARK: - Private

    private func ko_installHierarchy() {
        backgroundColor = .clear

        ko_trackLayer.backgroundColor = ko_appearance.ko_trackColor.cgColor
        ko_trackLayer.masksToBounds = false
        ko_trackLayer.shadowColor = UIColor.black.cgColor
        ko_trackLayer.shadowOffset = CGSize(width: 0, height: 1)
        ko_trackLayer.shadowRadius = 3
        ko_trackLayer.shadowOpacity = 0.18
        layer.addSublayer(ko_trackLayer)

        ko_gradientLayer.startPoint = CGPoint(x: 0, y: 0.5)
        ko_gradientLayer.endPoint = CGPoint(x: 1, y: 0.5)
        layer.addSublayer(ko_gradientLayer)
        ko_applyColors()

        ko_progressMask.fillColor = UIColor.clear.cgColor
        ko_progressMask.strokeColor = UIColor.black.cgColor
        ko_progressMask.lineCap = .round
        ko_progressMask.strokeStart = 0
        ko_progressMask.strokeEnd = 0
        ko_gradientLayer.mask = ko_progressMask

        ko_percentLabel.font = ko_appearance.ko_labelFont
        ko_percentLabel.textColor = ko_appearance.ko_labelColor
        ko_percentLabel.textAlignment = .center
        ko_percentLabel.adjustsFontSizeToFitWidth = true
        ko_percentLabel.minimumScaleFactor = 0.7
        ko_percentLabel.isHidden = !ko_appearance.ko_showsPercentage
        addSubview(ko_percentLabel)
    }

    private func ko_applyColors() {
        let colors = ko_appearance.ko_gradientColors.map(\.cgColor)
        ko_gradientLayer.colors = colors.isEmpty ? [UIColor.white.cgColor, UIColor.white.cgColor] : colors
        ko_trackLayer.backgroundColor = ko_appearance.ko_trackColor.cgColor
    }

    private func ko_applyGeometry() {
        let barHeight = bounds.height
        let cornerRadius = barHeight / 2

        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = cornerRadius

        ko_gradientLayer.frame = bounds
        ko_gradientLayer.cornerRadius = cornerRadius
        ko_gradientLayer.masksToBounds = true

        ko_trackLayer.shadowPath = UIBezierPath(roundedRect: ko_trackLayer.bounds, cornerRadius: cornerRadius).cgPath

        ko_percentLabel.frame = bounds

        let linePath = UIBezierPath()
        linePath.move(to: CGPoint(x: cornerRadius, y: barHeight / 2))
        linePath.addLine(to: CGPoint(x: max(cornerRadius, bounds.width - cornerRadius), y: barHeight / 2))
        ko_progressMask.path = linePath.cgPath
        ko_progressMask.lineWidth = barHeight

        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressMask.strokeEnd = ko_displayedProgress
        if ko_appearance.ko_showsPercentage {
            ko_percentLabel.text = String(format: "%d%%", Int(round(ko_displayedProgress * 100)))
        }
        CATransaction.commit()
    }
}
