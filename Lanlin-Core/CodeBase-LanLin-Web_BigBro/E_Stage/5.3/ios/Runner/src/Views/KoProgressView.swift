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

        let text = String(format: "%d%%", Int(target * 100))

        if !animated {
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            ko_progressLayer.strokeEnd = target
            ko_percentLabel.text = text
            CATransaction.commit()
            return
        }

        let timing = CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0)
        CATransaction.begin()
        CATransaction.setAnimationDuration(0.6)
        CATransaction.setAnimationTimingFunction(timing)
        ko_progressLayer.strokeEnd = target
        CATransaction.commit()

        let fade = CATransition()
        fade.duration = 0.25
        fade.type = .fade
        ko_percentLabel.layer.add(fade, forKey: nil)
        ko_percentLabel.text = text
    }

    private func ko_setupLayers() {
        backgroundColor = .clear

        ko_percentLabel = UILabel()
        ko_percentLabel.font = .monospacedDigitSystemFont(ofSize: 16, weight: .bold)
        ko_percentLabel.textColor = .white
        ko_percentLabel.textAlignment = .center

        ko_trackLayer = CALayer()
        ko_trackLayer.backgroundColor = UIColor(
            red: 50.0 / 255.0, green: 45.0 / 255.0, blue: 60.0 / 255.0, alpha: 1
        ).cgColor

        ko_progressLayer = CAShapeLayer()
        ko_progressLayer.fillColor = nil
        ko_progressLayer.strokeColor = UIColor.white.cgColor
        ko_progressLayer.lineCap = .round
        ko_progressLayer.strokeStart = 0
        ko_progressLayer.strokeEnd = 0

        ko_gradientLayer = ko_buildMaskedGradient()

        layer.addSublayer(ko_trackLayer)
        layer.addSublayer(ko_gradientLayer)
        addSubview(ko_percentLabel)
    }

    /// Produces a pre-wired gradient layer with mask relationship established
    private func ko_buildMaskedGradient() -> CAGradientLayer {
        let gradient = CAGradientLayer()
        gradient.startPoint = CGPoint(x: 0, y: 0.5)
        gradient.endPoint = CGPoint(x: 1, y: 0.5)
        let fromColor = UIColor(red: 150.0 / 255.0, green: 110.0 / 255.0, blue: 180.0 / 255.0, alpha: 1)
        let toColor = UIColor(red: 100.0 / 255.0, green: 130.0 / 255.0, blue: 180.0 / 255.0, alpha: 1)
        gradient.colors = [fromColor.cgColor, toColor.cgColor]
        gradient.mask = ko_progressLayer
        return gradient
    }

    private func ko_refreshLayout() {
        let size = bounds.size
        let radius = size.height * 0.5
        let center = CGPoint(x: size.width * 0.5, y: size.height * 0.5)

        ko_trackLayer.bounds = CGRect(origin: .zero, size: size)
        ko_trackLayer.position = center
        ko_trackLayer.cornerRadius = radius

        ko_gradientLayer.bounds = CGRect(origin: .zero, size: size)
        ko_gradientLayer.position = center

        ko_percentLabel.frame = bounds

        let startX = radius
        let endX = size.width - radius
        let path = UIBezierPath()
        path.move(to: CGPoint(x: startX, y: radius))
        path.addLine(to: CGPoint(x: endX, y: radius))
        ko_progressLayer.path = path.cgPath
        ko_progressLayer.lineWidth = size.height

        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
    }
}
