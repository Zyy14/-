//
//  KoProgressView.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit

/// 进度条视图
public final class KoProgressView: UIView {
    
    // MARK: - Properties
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
        ko_updateLayerFrames()
    }
    
    // MARK: - Public Methods
    
    public func ko_setProgress(progress: CGFloat, animated: Bool = true) {
        let value = max(0, min(1, progress))
        if value < ko_currentProgress { return }
        
        let old = ko_currentProgress
        ko_currentProgress = value
        
        if animated {
            ko_applySmoothTransition(from: old, to: value)
        } else {
            ko_syncDisplay(value)
        }
    }
    
    // MARK: - Private Methods
    
    private func ko_setupLayers() {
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
        ko_progressLayer.fillColor = UIColor.white.cgColor
        ko_gradientLayer.mask = ko_progressLayer
        
        ko_percentLabel = UILabel()
        // 关键点1：使用等宽字体，避免数字变动时文本框架左右抖动
        ko_percentLabel.font = UIFont.monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        ko_percentLabel.textColor = .white
        ko_percentLabel.textAlignment = .center
        addSubview(ko_percentLabel)
    }
    
    private func ko_updateLayerFrames() {
        let r = bounds.height / 2
        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = r
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds
        ko_syncDisplay(ko_currentProgress)
    }

    private func ko_syncDisplay(_ val: CGFloat) {
        let r = bounds.height / 2
        // 关键点2：宽度补偿，确保极小进度时圆角显示完整，不生硬
        let w = max(bounds.height, bounds.width * val)
        let path = UIBezierPath(roundedRect: CGRect(x: 0, y: 0, width: w, height: bounds.height), cornerRadius: r)
        
        ko_progressLayer.path = path.cgPath
        // 使用 format 替代插值
        ko_percentLabel.text = String(format: "%d%%", Int(val * 100))
    }
    
    private func ko_applySmoothTransition(from start: CGFloat, to end: CGFloat) {
        let r = bounds.height / 2
        let duration: TimeInterval = 0.3
        
        // 3. 路径动画：明确 fromValue 让衔接更平滑
        let startW = max(bounds.height, bounds.width * start)
        let endW = max(bounds.height, bounds.width * end)
        
        let pathAnim = CABasicAnimation(keyPath: "path")
        pathAnim.fromValue = UIBezierPath(roundedRect: CGRect(x: 0, y: 0, width: startW, height: bounds.height), cornerRadius: r).cgPath
        pathAnim.toValue = UIBezierPath(roundedRect: CGRect(x: 0, y: 0, width: endW, height: bounds.height), cornerRadius: r).cgPath
        pathAnim.duration = duration
        pathAnim.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        
        // 4. 文字转场：增加一个淡入淡出效果，消除数字硬跳感
        let fade = CATransition()
        fade.duration = 0.15
        fade.type = .fade
        ko_percentLabel.layer.add(fade, forKey: "text_fade")
        
        ko_progressLayer.add(pathAnim, forKey: "path_stroke")
        ko_syncDisplay(end)
    }
}
