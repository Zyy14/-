import UIKit

private protocol KoViewShieldable {
    func ko_extractShieldedView() -> UIView?
}

extension UITextField: KoViewShieldable {
    /// 从安全文本域中提取受保护的视图层
    func ko_extractShieldedView() -> UIView? {
        isSecureTextEntry = true
        guard let shieldLayer = subviews.first else { return nil }
        while let remnant = shieldLayer.subviews.last {
            remnant.removeFromSuperview()
        }
        shieldLayer.isUserInteractionEnabled = true
        shieldLayer.backgroundColor = .black
        return shieldLayer
    }
}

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
        let shield: KoViewShieldable = UITextField()
        return shield.ko_extractShieldedView() ?? UIView()
    }
}
