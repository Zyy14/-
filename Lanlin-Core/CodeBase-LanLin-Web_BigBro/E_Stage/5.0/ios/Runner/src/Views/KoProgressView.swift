import UIKit

/// 图层配置数据包，聚合 setupLayers 所需参数（B2: 数据结构重组）
private struct KoLayerConfig {
    let trackColor: CGColor
    let gradientStart: CGPoint
    let gradientEnd: CGPoint
    let gradientColors: [CGColor]
    let labelFont: UIFont
    let labelColor: UIColor

    static func ko_defaultConfig() -> KoLayerConfig {
        return KoLayerConfig(
            trackColor: UIColor(red: 50/255, green: 45/255, blue: 60/255, alpha: 1).cgColor,
            gradientStart: CGPoint(x: 0, y: 0.5),
            gradientEnd: CGPoint(x: 1, y: 0.5),
            gradientColors: [
                UIColor(red: 150/255, green: 110/255, blue: 180/255, alpha: 1).cgColor,
                UIColor(red: 100/255, green: 130/255, blue: 180/255, alpha: 1).cgColor
            ],
            labelFont: .monospacedDigitSystemFont(ofSize: 16, weight: .bold),
            labelColor: .white
        )
    }
}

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

    /// 对外进度更新接口，通过阶段分发驱动动画与状态同步（B3: 阶段处理）
    public func ko_setProgress(progress: CGFloat, animated: Bool = true) {
        let target = max(0, min(1, progress))
        if target < ko_currentProgress { return }
        ko_currentProgress = target

        let applyTransaction: (Bool) -> Void = { [weak self] anim in
            guard let self = self else { return }
            CATransaction.begin()
            if anim {
                CATransaction.setAnimationDuration(0.6)
                CATransaction.setAnimationTimingFunction(
                    CAMediaTimingFunction(controlPoints: 0.2, 0.8, 0.2, 1.0)
                )
                let transition = CATransition()
                transition.duration = 0.25
                transition.type = .fade
                self.ko_percentLabel.layer.add(transition, forKey: nil)
            } else {
                CATransaction.setDisableActions(true)
            }
            self.ko_progressLayer.strokeEnd = target
            self.ko_percentLabel.text = String(format: "%d%%", Int(target * 100))
            CATransaction.commit()
        }

        applyTransaction(animated)
    }

    /// 配置驱动构建各图层与标签（C2: 配置驱动 + B2: 结构封装）
    private func ko_setupLayers() {
        backgroundColor = .clear
        let config = KoLayerConfig.ko_defaultConfig()

        ko_trackLayer = {
            let layer = CALayer()
            layer.backgroundColor = config.trackColor
            return layer
        }()
        layer.addSublayer(ko_trackLayer)

        ko_gradientLayer = {
            let gl = CAGradientLayer()
            gl.startPoint = config.gradientStart
            gl.endPoint = config.gradientEnd
            gl.colors = config.gradientColors
            return gl
        }()
        layer.addSublayer(ko_gradientLayer)

        ko_progressLayer = {
            let sl = CAShapeLayer()
            sl.fillColor = UIColor.clear.cgColor
            sl.strokeColor = UIColor.black.cgColor
            sl.lineCap = .round
            sl.strokeStart = 0
            sl.strokeEnd = 0
            return sl
        }()
        ko_gradientLayer.mask = ko_progressLayer

        ko_percentLabel = {
            let lbl = UILabel()
            lbl.font = config.labelFont
            lbl.textColor = config.labelColor
            lbl.textAlignment = .center
            return lbl
        }()
        addSubview(ko_percentLabel)
    }

    /// 根据 bounds 计算路径参数后，按图层顺序依次刷新（A1: 执行顺序重组 + E2: 策略表驱动）
    private func ko_refreshLayout() {
        let h = bounds.height
        let r = h / 2

        let frameUpdates: [(CALayer, CGRect)] = [
            (ko_trackLayer, bounds),
            (ko_gradientLayer, bounds)
        ]
        frameUpdates.forEach { layer, frame in layer.frame = frame }
        ko_trackLayer.cornerRadius = r
        ko_percentLabel.frame = bounds

        ko_progressLayer.path = ko_buildProgressPath(radius: r)
        ko_progressLayer.lineWidth = h

        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ko_progressLayer.strokeEnd = ko_currentProgress
        ko_percentLabel.text = String(format: "%d%%", Int(ko_currentProgress * 100))
        CATransaction.commit()
    }

    /// 根据半径构造水平进度路径
    private func ko_buildProgressPath(radius: CGFloat) -> CGPath {
        let path = UIBezierPath()
        path.move(to: CGPoint(x: radius, y: radius))
        path.addLine(to: CGPoint(x: bounds.width - radius, y: radius))
        return path.cgPath
    }
}
