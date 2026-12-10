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
    /// 功能：根据系统版本创建特殊的安全视图或普通视图，用于防护特定系统版本的安全问题
    /// 重构检查重点：系统版本判断逻辑，安全视图创建方式，兼容性处理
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
    /// 功能：设置进度值，支持动画和非动画模式，防止进度回退
    /// 重构检查重点：进度回退逻辑的合理性，动画管理，边界值处理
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
    /// 功能：初始化动画参数，创建并启动CADisplayLink进行动画渲染
    /// 重构检查重点：动画时长配置，DisplayLink的内存管理，动画中断处理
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
    /// 功能：销毁CADisplayLink，停止动画渲染
    /// 重构检查重点：资源清理的完整性，内存泄漏防范
    fileprivate func ko_stopAnimation() {
        ko_displayLink?.invalidate()
        ko_displayLink = nil
    }
    
    /// 处理动画帧更新
    /// 功能：计算动画进度，更新进度值，处理动画完成
    /// 重构检查重点：时间计算精度，动画缓动函数的选择，边界情况处理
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
    /// 功能：实现easeInOut缓动效果，使动画看起来更加自然
    /// 重构检查重点：数学公式的正确性，是否可以抽取为通用的动画工具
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
    /// 功能：绘制圆角矩形的进度条背景轨道，使用深色填充
    /// 重构检查重点：圆角半径计算，颜色配置的可定制性，绘制性能优化
    private func ko_drawTrack(in rect: CGRect) {
        let cornerRadius: CGFloat = rect.height / 2
        let trackPath = UIBezierPath(roundedRect: rect, cornerRadius: cornerRadius)
        UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).setFill()
        trackPath.fill()
    }

    /// 绘制进度条填充部分
    /// 功能：根据当前进度绘制渐变色的进度填充，使用紫蓝渐变效果
    /// 重构检查重点：渐变色配置，进度宽度计算，图形上下文管理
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
    /// 功能：在进度条中央绘制百分比文本，包含阴影效果
    /// 重构检查重点：文本居中计算，字体大小适配，阴影效果配置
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

