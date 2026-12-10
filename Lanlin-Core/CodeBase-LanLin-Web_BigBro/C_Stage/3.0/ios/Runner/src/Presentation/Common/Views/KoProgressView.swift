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
    private var ko_displayProgress: CGFloat = 0 // 用于绘制的进度
    
    private var ko_progress: CGFloat {
        get { return ko_displayProgress }
        set {
            layer.removeAnimation(forKey: "progressAnimation")
            ko_displayProgress = newValue
            setNeedsDisplay()
        }
    }
    
    // MARK: - Public Methods
    
    /// 设置进度
    public func ko_setProgress(progress: CGFloat, animated: Bool = true) {
        let clamped = max(0, min(1, progress))
        
        guard clamped >= ko_displayProgress else { return }
        
        guard animated else {
            ko_progress = clamped
            return
        }
        
        // 使用 CATransaction 实现平滑动画
        CATransaction.begin()
        CATransaction.setAnimationDuration(0.3)
        
        // 创建定时器在动画期间持续触发重绘
        let startTime = CACurrentMediaTime()
        let startProgress = ko_displayProgress
        let delta = clamped - startProgress
        
        let timer = Timer.scheduledTimer(withTimeInterval: 1.0 / 60.0, repeats: true) { [weak self] timer in
            guard let self = self else {
                timer.invalidate()
                return
            }
            
            let elapsed = CACurrentMediaTime() - startTime
            let duration: CFTimeInterval = 0.3
            
            if elapsed >= duration {
                self.ko_displayProgress = clamped
                self.setNeedsDisplay()
                timer.invalidate()
            } else {
                // easeInOut 曲线近似
                let t = elapsed / duration
                let easeT = t < 0.5 ? 2 * t * t : 1 - pow(-2 * t + 2, 2) / 2
                self.ko_displayProgress = startProgress + delta * CGFloat(easeT)
                self.setNeedsDisplay()
            }
        }
        
        RunLoop.current.add(timer, forMode: .common)
        CATransaction.commit()
    }
    
    // MARK: - Drawing
    public override func draw(_ rect: CGRect) {
        super.draw(rect)
        guard let ctx = UIGraphicsGetCurrentContext() else { return }
        
        ko_drawTrack(rect: rect)
        ko_drawProgress(rect: rect, context: ctx)
        ko_drawPercentage(rect: rect)
    }
    
    // MARK: - Private Methods
    
    /// 绘制背景轨道
    private func ko_drawTrack(rect: CGRect) {
        let radius = rect.height / 2
        let path = UIBezierPath(roundedRect: rect, cornerRadius: radius)
        UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).setFill()
        path.fill()
    }
    
    /// 绘制进度填充
    private func ko_drawProgress(rect: CGRect, context: CGContext) {
        guard ko_progress > 0 else { return }
        
        let radius = rect.height / 2
        let progressRect = CGRect(
            x: 0,
            y: 0,
            width: rect.width * ko_progress,
            height: rect.height
        )
        
        let path = UIBezierPath(roundedRect: progressRect, cornerRadius: radius)
        
        let colors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        
        let gradient = CGGradient(
            colorsSpace: CGColorSpaceCreateDeviceRGB(),
            colors: colors as CFArray,
            locations: [0, 1]
        )!
        
        context.saveGState()
        context.addPath(path.cgPath)
        context.clip()
        context.drawLinearGradient(
            gradient,
            start: CGPoint(x: 0, y: rect.midY),
            end: CGPoint(x: progressRect.width, y: rect.midY),
            options: []
        )
        context.restoreGState()
    }
    
    /// 绘制百分比文本
    private func ko_drawPercentage(rect: CGRect) {
        let percentage = Int(ko_progress * 100)
        let text = String(format: "%d%%", percentage)
        
        let shadow = NSShadow()
        shadow.shadowColor = UIColor.black
        shadow.shadowOffset = CGSize(width: 0, height: 1)
        shadow.shadowBlurRadius = 0.3
        
        let attrs: [NSAttributedString.Key: Any] = [
            .font: UIFont.boldSystemFont(ofSize: 16),
            .foregroundColor: UIColor.white,
            .shadow: shadow
        ]
        
        let size = text.size(withAttributes: attrs)
        let point = CGPoint(
            x: rect.midX - size.width / 2,
            y: rect.midY - size.height / 2
        )
        
        text.draw(at: point, withAttributes: attrs)
    }
    
}
