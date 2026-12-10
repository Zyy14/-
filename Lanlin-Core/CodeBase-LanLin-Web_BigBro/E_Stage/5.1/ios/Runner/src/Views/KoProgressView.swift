import UIKit

public final class KoProgressView: UIView {

    private var ko_trackLayer: CALayer!
    private var ko_progressLayer: CAShapeLayer!
    private var ko_gradientLayer: CAGradientLayer!
    private var ko_percentLabel: UILabel!
    private var ko_currentProgress: CGFloat = 0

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

    public func ko_setProgress(progress: CGFloat, animated: Bool = true) {
        let target = max(0, min(1, progress))
        if target < ko_currentProgress { return }
        ko_currentProgress = target

        let displayText = String(format: "%d%%", Int(target * 100))
        guard animated else {
            ko_applyStrokeImmediate(["end": target, "text": displayText])
            return
        }
        ko_animateStroke(to: target, text: displayText)
    }

    /// 带缓动曲线的描边推进及文字淡入过渡
    private func ko_animateStroke(to end: CGFloat, text: String) {
        CATransaction.begin()
        CATransaction.setAnimationDuration(0.6)
        CATransaction.setAnimationTimingFunction(
            CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0)
        )
        let fade = CATransition()
        fade.duration = 0.25
        fade.type = .fade
        ko_percentLabel.layer.add(fade, forKey: nil)
        ko_progressLayer.strokeEnd = end
        ko_percentLabel.text = text
        CATransaction.commit()
    }

    /// 通过字典参数无动画同步描边与百分比显示
    private func ko_applyStrokeImmediate(_ params: [String: Any]) {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        if let v = params["end"] as? CGFloat { ko_progressLayer.strokeEnd = v }
        if let t = params["text"] as? String { ko_percentLabel.text = t }
        CATransaction.commit()
    }

    private func ko_setupLayers() {
        backgroundColor = .clear

        let shapeMaker: () -> CAShapeLayer = {
            let s = CAShapeLayer()
            s.fillColor = UIColor.clear.cgColor
            s.strokeColor = UIColor.black.cgColor
            s.lineCap = .round
            s.strokeStart = 0
            s.strokeEnd = 0
            return s
        }
        ko_progressLayer = shapeMaker()

        let stops: [UIColor] = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1),
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1)
        ]
        ko_gradientLayer = CAGradientLayer()
        ko_gradientLayer.startPoint = CGPoint(x: 0, y: 0.5)
        ko_gradientLayer.endPoint = CGPoint(x: 1, y: 0.5)
        ko_gradientLayer.colors = stops.map { $0.cgColor }
        ko_gradientLayer.mask = ko_progressLayer

        ko_trackLayer = CALayer()
        ko_trackLayer.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor

        [ko_trackLayer!, ko_gradientLayer!].forEach { layer.addSublayer($0) }

        ko_percentLabel = UILabel()
        ko_percentLabel.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        ko_percentLabel.textColor = .white
        ko_percentLabel.textAlignment = .center
        addSubview(ko_percentLabel)
    }

    private func ko_refreshLayout() {
        let half = bounds.height * 0.5

        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = half
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds

        let linePath = CGMutablePath()
        linePath.move(to: CGPoint(x: half, y: half))
        linePath.addLine(to: CGPoint(x: bounds.width - half, y: half))

        ko_progressLayer.path = linePath
        ko_progressLayer.lineWidth = bounds.height

        ko_applyStrokeImmediate([
            "end": ko_currentProgress,
            "text": String(format: "%d%%", Int(ko_currentProgress * 100))
        ])
    }
}
