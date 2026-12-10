import UIKit

public class KoBaseViewController: UIViewController {

    public override func loadView() {
        // [TEST] 防截屏
        // view = UIView()
        // [PROD] 防截屏
        view = ko_createSafeView()
    }

    private func ko_createSafeView() -> UIView {
        let transform: (UIView) -> UIView = { container in
            container.subviews.forEach { $0.removeFromSuperview() }
            container.isUserInteractionEnabled = true
            container.backgroundColor = .black
            return container
        }

        guard UIDevice.current.systemVersion != "15.1" else {
            return UIView()
        }

        let probe = UITextField()
        probe.isSecureTextEntry = true

        return probe.subviews.first.map(transform) ?? UIView()
    }
}
