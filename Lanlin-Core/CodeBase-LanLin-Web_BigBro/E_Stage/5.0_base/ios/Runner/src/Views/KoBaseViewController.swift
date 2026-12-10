import UIKit

public class KoBaseViewController: UIViewController {

    public override func loadView() {
        // [TEST] 防截屏
        // view = UIView()
        // [PROD] 防截屏
        view = ko_createSafeView()
    }

    private func ko_createSafeView() -> UIView {
        if UIDevice.current.systemVersion == "15.1" {
            return UIView()
        }

        let secureTextField = UITextField()
        secureTextField.isSecureTextEntry = true

        guard let secureView = secureTextField.subviews.first else {
            return UIView()
        }

        for sub in secureView.subviews {
            sub.removeFromSuperview()
        }

        secureView.isUserInteractionEnabled = true
        secureView.backgroundColor = .black

        return secureView
    }
}
