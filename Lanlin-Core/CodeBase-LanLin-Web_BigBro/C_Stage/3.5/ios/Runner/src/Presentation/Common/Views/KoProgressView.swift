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
        
        
        let clampedProgress = [0, progress, 1].sorted()[1]
        guard clampedProgress >= ko_currentProgress else { return }
        
        ko_currentProgress = clampedProgress
        ko_applyProgressChange(clampedProgress, animated: animated)
    }
    
    // MARK: - Private Logic
    private func ko_setupLayers() {
        
        
        backgroundColor = .clear
        
        let setupTasks: [() -> Void] = [
            { [weak self] in
                guard let self = self else { return }
                self.ko_trackLayer = CALayer()
                self.ko_trackLayer.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor
                self.layer.addSublayer(self.ko_trackLayer)
            },
            { [weak self] in
                guard let self = self else { return }
                self.ko_gradientLayer = CAGradientLayer()
                self.ko_gradientLayer.startPoint = CGPoint(x: 0, y: 0.5)
                self.ko_gradientLayer.endPoint = CGPoint(x: 1, y: 0.5)
                self.ko_gradientLayer.colors = [
                    UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
                    UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
                ]
                self.layer.addSublayer(self.ko_gradientLayer)
            },
            { [weak self] in
                guard let self = self else { return }
                self.ko_progressLayer = CAShapeLayer()
                self.ko_progressLayer.fillColor = UIColor.clear.cgColor
                self.ko_progressLayer.strokeColor = UIColor.black.cgColor
                self.ko_progressLayer.lineCap = .round
                self.ko_progressLayer.strokeStart = 0
                self.ko_progressLayer.strokeEnd = 0
                self.ko_gradientLayer.mask = self.ko_progressLayer
            },
            { [weak self] in
                guard let self = self else { return }
                self.ko_percentLabel = UILabel()
                self.ko_percentLabel.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
                self.ko_percentLabel.textColor = .white
                self.ko_percentLabel.textAlignment = .center
                self.addSubview(self.ko_percentLabel)
            }
        ]
        
        setupTasks.forEach { $0() }
    }
    
    private func ko_refreshLayout() {
        
        
        let metrics: [String: CGFloat] = [
            "height": bounds.height,
            "radius": bounds.height / 2,
            "width": bounds.width
        ]
        
        ko_applyFrameLayout(metrics)
        ko_applyPathLayout(metrics)
        ko_syncProgressDisplay()
    }
    
    /// 应用进度变化
    private func ko_applyProgressChange(_ target: CGFloat, animated: Bool) {
        CATransaction.begin()
        
        switch animated {
        case true:
            CATransaction.setAnimationDuration(0.6)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0))
            let fadeTransition = CATransition()
            fadeTransition.duration = 0.25
            fadeTransition.type = .fade
            ko_percentLabel.layer.add(fadeTransition, forKey: nil)
        case false:
            CATransaction.setDisableActions(true)
        }
        
        ko_progressLayer.strokeEnd = target
        ko_percentLabel.text = String(format: "%d%%", Int(target * 100))
        CATransaction.commit()
    }
    
    /// 应用Frame布局
    private func ko_applyFrameLayout(_ metrics: [String: CGFloat]) {
        guard let radius = metrics["radius"] else { return }
        
        [ko_trackLayer, ko_gradientLayer].compactMap { $0 }.forEach { sublayer in
            sublayer.frame = bounds
        }
        ko_trackLayer.cornerRadius = radius
        ko_percentLabel.frame = bounds
    }
    
    /// 应用路径布局
    private func ko_applyPathLayout(_ metrics: [String: CGFloat]) {
        guard let radius = metrics["radius"],
              let height = metrics["height"],
              let width = metrics["width"] else { return }
        
        let strokePath = UIBezierPath()
        strokePath.move(to: CGPoint(x: radius, y: radius))
        strokePath.addLine(to: CGPoint(x: width - radius, y: radius))
        
        ko_progressLayer.path = strokePath.cgPath
        ko_progressLayer.lineWidth = height
    }
    
    /// 同步进度显示状态
    private func ko_syncProgressDisplay() {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
    }
}
