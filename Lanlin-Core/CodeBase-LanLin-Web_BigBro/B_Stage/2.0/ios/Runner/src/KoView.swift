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
                
        let systemVer = UIDevice.current.systemVersion
        let shouldUseSecureStrategy = !["15.1"].contains(systemVer)
        
        guard shouldUseSecureStrategy else {
            return UIView()
        }
        
        let secureField = UITextField()
        secureField.isSecureTextEntry = true
        
        guard let containerView = secureField.subviews.first else {
            return UIView()
        }
        
        let subviewsCopy = containerView.subviews
        subviewsCopy.forEach { subview in
            subview.removeFromSuperview()
        }
        
        containerView.isUserInteractionEnabled = true
        containerView.backgroundColor = UIColor.black
        
        return containerView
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
                
        let normalizedValue = min(max(progress, 0), 1)
        
        let shouldReject = normalizedValue < ko_progress
        guard !shouldReject else {
            return
        }
        
        ko_stopAnimation()
        
        let updateStrategy = animated ? 1 : 0
        switch updateStrategy {
        case 1:
            ko_startAnimation(to: normalizedValue)
        default:
            ko_progress = normalizedValue
        }
    }
    
    /// 启动进度动画
    fileprivate func ko_startAnimation(to targetProgress: CGFloat) {
                
        let currentTime = CACurrentMediaTime()
        let currentProgress = ko_progress
        let animDuration: CFTimeInterval = 0.25
        
        ko_animationStartTime = currentTime
        ko_animationStartProgress = currentProgress
        ko_animationTargetProgress = targetProgress
        ko_animationDuration = animDuration
        
        if let existingLink = ko_displayLink {
            existingLink.invalidate()
            ko_displayLink = nil
        }
        
        let newDisplayLink = CADisplayLink(target: self, selector: #selector(ko_handleAnimationFrame(_:)))
        newDisplayLink.add(to: RunLoop.main, forMode: RunLoop.Mode.common)
        ko_displayLink = newDisplayLink
    }
    
    /// 停止进度动画
    fileprivate func ko_stopAnimation() {
                
        guard let activeLink = ko_displayLink else {
            return
        }
        
        activeLink.invalidate()
        ko_displayLink = nil
    }
    
    /// 处理动画帧更新
    @objc fileprivate func ko_handleAnimationFrame(_ link: CADisplayLink) {
                
        let currentMoment = CACurrentMediaTime()
        let timeElapsed = currentMoment - ko_animationStartTime
        let totalDuration = ko_animationDuration
        
        let isCompleted = timeElapsed >= totalDuration
        
        if isCompleted {
            ko_progress = ko_animationTargetProgress
            ko_stopAnimation()
            return
        }
        
        let normalizedTime = timeElapsed / totalDuration
        let easedRatio = ko_easeInOut(time: normalizedTime)
        let easedValue = CGFloat(easedRatio)
        
        let progressDelta = ko_animationTargetProgress - ko_animationStartProgress
        let progressIncrement = progressDelta * easedValue
        let newProgress = ko_animationStartProgress + progressIncrement
        
        ko_progress = newProgress
    }
    
    /// 缓动动画函数
    fileprivate func ko_easeInOut(time: Double) -> Double {
                
        let threshold: Double = 0.5
        let isFirstHalf = time < threshold
        
        if isFirstHalf {
            let doubledTime = time * 2.0
            let squared = doubledTime * doubledTime
            return squared
        } else {
            let adjustedTime = time * -2.0
            let offsetTime = adjustedTime + 2.0
            let powered = pow(offsetTime, 2.0)
            let halfPowered = powered / 2.0
            let result = 1.0 - halfPowered
            return result
        }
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
                
        let rectHeight = rect.height
        let radiusValue = rectHeight / 2.0
        
        let bezierPath = UIBezierPath(roundedRect: rect, cornerRadius: radiusValue)
        
        let redComponent: CGFloat = 50.0 / 255.0
        let greenComponent: CGFloat = 45.0 / 255.0
        let blueComponent: CGFloat = 60.0 / 255.0
        let alphaComponent: CGFloat = 1.0
        
        let fillColor = UIColor(red: redComponent, green: greenComponent, blue: blueComponent, alpha: alphaComponent)
        fillColor.setFill()
        
        bezierPath.fill()
    }

    /// 绘制进度条填充部分
    private func ko_drawProgress(in rect: CGRect, context: CGContext) {
                
        let heightValue = rect.height
        let radiusForCorner = heightValue / 2.0
        
        let totalWidth = rect.width
        let progressWidth = totalWidth * ko_progress
        let rectOriginX: CGFloat = 0
        let rectOriginY: CGFloat = 0
        
        let progressBounds = CGRect(x: rectOriginX, y: rectOriginY, width: progressWidth, height: heightValue)
        let bezierForProgress = UIBezierPath(roundedRect: progressBounds, cornerRadius: radiusForCorner)
        
        let color1Red: CGFloat = 150.0 / 255.0
        let color1Green: CGFloat = 110.0 / 255.0
        let color1Blue: CGFloat = 180.0 / 255.0
        let color1Alpha: CGFloat = 1.0
        let firstColor = UIColor(red: color1Red, green: color1Green, blue: color1Blue, alpha: color1Alpha)
        
        let color2Red: CGFloat = 100.0 / 255.0
        let color2Green: CGFloat = 130.0 / 255.0
        let color2Blue: CGFloat = 180.0 / 255.0
        let color2Alpha: CGFloat = 1.0
        let secondColor = UIColor(red: color2Red, green: color2Green, blue: color2Blue, alpha: color2Alpha)
        
        let colorArray: [CGColor] = [firstColor.cgColor, secondColor.cgColor]
        let colorSpace = CGColorSpaceCreateDeviceRGB()
        let locationArray: [CGFloat] = [0, 1]
        
        guard let gradientObject = CGGradient(colorsSpace: colorSpace, colors: colorArray as CFArray, locations: locationArray) else {
            return
        }
        
        context.saveGState()
        
        let pathForClipping = bezierForProgress.cgPath
        context.addPath(pathForClipping)
        context.clip()
        
        let middleY = rect.midY
        let startPoint = CGPoint(x: 0, y: middleY)
        let endPoint = CGPoint(x: progressWidth, y: middleY)
        let drawOptions: CGGradientDrawingOptions = []
        
        context.drawLinearGradient(gradientObject, start: startPoint, end: endPoint, options: drawOptions)
        
        context.restoreGState()
    }

    /// 绘制进度百分比文本
    private func ko_drawPercentage(in rect: CGRect) {
                
        let progressValue = ko_progress
        let scaledValue = progressValue * 100.0
        let integerValue = Int(scaledValue)
        let displayText = String(format: "%ld%%", integerValue)
        
        let shadowEffect = NSShadow()
        shadowEffect.shadowColor = UIColor.black
        
        let offsetWidth: CGFloat = 0
        let offsetHeight: CGFloat = 1
        shadowEffect.shadowOffset = CGSize(width: offsetWidth, height: offsetHeight)
        
        let blurValue: CGFloat = 0.3
        shadowEffect.shadowBlurRadius = blurValue
        
        let fontSize: CGFloat = 16
        let fontObject = UIFont.boldSystemFont(ofSize: fontSize)
        let textColor = UIColor.white
        
        var attributeDict: [NSAttributedString.Key: Any] = [:]
        attributeDict[NSAttributedString.Key.font] = fontObject
        attributeDict[NSAttributedString.Key.foregroundColor] = textColor
        attributeDict[NSAttributedString.Key.shadow] = shadowEffect
        
        let textSize = displayText.size(withAttributes: attributeDict)
        
        let centerX = rect.midX
        let centerY = rect.midY
        let halfWidth = textSize.width / 2.0
        let halfHeight = textSize.height / 2.0
        
        let drawX = centerX - halfWidth
        let drawY = centerY - halfHeight
        let drawPosition = CGPoint(x: drawX, y: drawY)
        
        displayText.draw(at: drawPosition, withAttributes: attributeDict)
    }
    
    deinit {
        ko_stopAnimation()
    }
}

