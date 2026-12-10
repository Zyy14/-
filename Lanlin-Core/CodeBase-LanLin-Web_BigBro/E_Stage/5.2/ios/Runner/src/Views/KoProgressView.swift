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
        guard target >= ko_currentProgress else { return }
        ko_currentProgress = target
        ko_applyVisualState(["stroke": target, "animate": animated])
    }

    private func ko_applyVisualState(_ state: [String: Any]) {
        let stroke = state["stroke"] as! CGFloat
        let animate = state["animate"] as! Bool
        let text = String(format: "%d%%", Int(stroke * 100))
        CATransaction.begin()
        guard animate else {
            CATransaction.setDisableActions(true)
            ko_progressLayer.strokeEnd = stroke
            ko_percentLabel.text = text
            CATransaction.commit()
            return
        }
        CATransaction.setAnimationDuration(0.6)
        CATransaction.setAnimationTimingFunction(
            CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0)
        )
        let fade = CATransition()
        fade.duration = 0.25
        fade.type = .fade
        ko_percentLabel.layer.add(fade, forKey: nil)
        ko_progressLayer.strokeEnd = stroke
        ko_percentLabel.text = text
        CATransaction.commit()
    }

    private func ko_setupLayers() {
        backgroundColor = .clear

        ko_percentLabel = UILabel()
        ko_progressLayer = CAShapeLayer()
        ko_gradientLayer = CAGradientLayer()
        ko_trackLayer = CALayer()

        ko_percentLabel.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        ko_percentLabel.textColor = .white
        ko_percentLabel.textAlignment = .center

        ko_trackLayer.backgroundColor = UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor

        ko_progressLayer.fillColor = UIColor.clear.cgColor
        ko_progressLayer.strokeColor = UIColor.black.cgColor
        ko_progressLayer.lineCap = .round
        ko_progressLayer.strokeStart = 0
        ko_progressLayer.strokeEnd = 0

        ko_gradientLayer.startPoint = CGPoint(x: 0, y: 0.5)
        ko_gradientLayer.endPoint = CGPoint(x: 1, y: 0.5)
        ko_gradientLayer.colors = [
            UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
            UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
        ]
        ko_gradientLayer.mask = ko_progressLayer

        layer.addSublayer(ko_trackLayer)
        layer.addSublayer(ko_gradientLayer)
        addSubview(ko_percentLabel)
    }

    private func ko_refreshLayout() {
        let geom = ko_resolveGeometry()
        let h = geom["h"]!
        let r = geom["r"]!
        let w = geom["w"]!

        ko_trackLayer.frame = bounds
        ko_trackLayer.cornerRadius = r
        ko_gradientLayer.frame = bounds
        ko_percentLabel.frame = bounds

        let origin = CGPoint(x: r, y: r)
        let destination = CGPoint(x: w - r, y: r)
        let path = UIBezierPath()
        path.move(to: origin)
        path.addLine(to: destination)
        ko_progressLayer.path = path.cgPath
        ko_progressLayer.lineWidth = h

        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
    }

    private func ko_resolveGeometry() -> [String: CGFloat] {
        let h = bounds.height
        return ["h": h, "r": h / 2, "w": bounds.width]
    }
}
