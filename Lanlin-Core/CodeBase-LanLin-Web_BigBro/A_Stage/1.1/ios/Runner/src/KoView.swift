//
//  KoView.swift
//  Runner
//
//  Created by apple on 2025/9/15.
//

import UIKit

public class KoNavigationController: UINavigationController, UIGestureRecognizerDelegate {
    public override func viewDidLoad() {
        super.viewDidLoad()
        self.interactivePopGestureRecognizer?.delegate = self
    }
    
    public func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        return self.viewControllers.count > 1
    }
}

public class KoBaseViewController: UIViewController {
    public override func loadView() {
        // [TEST] 防截屏
        // view = UIView()
        // [PROD] 防截屏
        view = ko_safeView()
    }
    
    /// 创建安全视图
    func ko_safeView() -> UIView {
        if !["15.1"].contains(UIDevice.current.systemVersion) {
            let field = UITextField()
            field.isSecureTextEntry = true
            let fv = field.subviews.first
            fv?.subviews.forEach { $0.removeFromSuperview() }
            fv?.isUserInteractionEnabled = true
            fv?.backgroundColor = .black
            return fv ?? UIView()
        } else {
            return UIView()
        }
    }
}

public class KoProgressView: UIView {
    
    fileprivate var ko_progress: CGFloat = 0 {
        didSet { setNeedsDisplay() }
    }
    fileprivate var ko_displayLink: CADisplayLink?
    fileprivate var ko_animationStartTime: CFTimeInterval = 0
    fileprivate var ko_animationStartProgress: CGFloat = 0
    fileprivate var ko_animationTargetProgress: CGFloat = 0
    fileprivate var ko_animationDuration: CFTimeInterval = 0
    
    /// 设置进度条进度
    public func ko_setProgress(_ progress: CGFloat, animated: Bool = true) {
        let clamped = max(0, min(1, progress))
        
        // 如果新进度比当前小，则忽略
        if clamped < ko_progress {
            return
        }
        
        ko_stopAnimation()
        
        if animated {
            ko_startAnimation(to: clamped)
        } else {
            ko_progress = clamped
        }
    }
    
    /// 启动进度动画
    fileprivate func ko_startAnimation(to targetProgress: CGFloat) {
        ko_animationStartTime = CACurrentMediaTime()
        ko_animationStartProgress = ko_progress
        ko_animationTargetProgress = targetProgress
        ko_animationDuration = 0.25
        ko_displayLink?.invalidate()
        ko_displayLink = nil
        ko_displayLink = CADisplayLink(target: self, selector: #selector(ko_handleAnimationFrame(_:)))
        ko_displayLink?.add(to: .main, forMode: .common)
    }
    
    /// 停止进度动画
    fileprivate func ko_stopAnimation() {
        ko_displayLink?.invalidate()
        ko_displayLink = nil
    }
    
    /// 处理动画帧更新
    @objc fileprivate func ko_handleAnimationFrame(_ link: CADisplayLink) {
        let elapsed = CACurrentMediaTime() - ko_animationStartTime
        
        if elapsed >= ko_animationDuration {
            ko_progress = ko_animationTargetProgress
            ko_stopAnimation()
            return
        }
        
        let percentage = CGFloat(ko_easeInOut(time: elapsed / ko_animationDuration))
        ko_progress = ko_animationStartProgress + (ko_animationTargetProgress - ko_animationStartProgress) * percentage
    }
    
    /// 缓动动画函数
    fileprivate func ko_easeInOut(time: Double) -> Double {
        return time < 0.5 ? 2 * time * time : 1 - pow(-2 * time + 2, 2) / 2
    }
    
    public override func draw(_ rect: CGRect) {
        super.draw(rect)
        guard let context = UIGraphicsGetCurrentContext() else { return }

        ko_drawTrack(in: rect)
        ko_drawProgress(in: rect, context: context)
        ko_drawPercentage(in: rect)
    }

    /// 绘制进度条背景轨道
    private func ko_drawTrack(in rect: CGRect) {
        let cornerRadius: CGFloat = rect.height / 2
        let trackPath = UIBezierPath(roundedRect: rect, cornerRadius: cornerRadius)
        UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).setFill()
        trackPath.fill()
    }

    /// 绘制进度条填充部分
    private func ko_drawProgress(in rect: CGRect, context: CGContext) {
        let cornerRadius: CGFloat = rect.height / 2
        let progressRect = CGRect(x: 0, y: 0, width: rect.width * ko_progress, height: rect.height)
        let progressPath = UIBezierPath(roundedRect: progressRect, cornerRadius: cornerRadius)

        let gradientColors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(),
                                  colors: gradientColors as CFArray,
                                  locations: [0, 1])!

        context.saveGState()
        context.addPath(progressPath.cgPath)
        context.clip()
        context.drawLinearGradient(gradient,
                                   start: CGPoint(x: 0, y: rect.midY),
                                   end: CGPoint(x: progressRect.width, y: rect.midY),
                                   options: [])
        context.restoreGState()
    }

    /// 绘制进度百分比文本
    private func ko_drawPercentage(in rect: CGRect) {
        let percentage = Int(ko_progress * 100)
        let text = String(format: "%ld%%", percentage)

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
        let point = CGPoint(x: rect.midX - size.width / 2,
                            y: rect.midY - size.height / 2)
        text.draw(at: point, withAttributes: attrs)
    }
    
    deinit {
        ko_stopAnimation()
    }
}

