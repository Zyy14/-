import UIKit

public class KoBaseViewController: UIViewController {

    public override func loadView() {
        // [TEST] 防截屏
        // view = UIView()
        // [PROD] 防截屏
        view = ko_createSafeView()
    }

    /// 清理并配置安全容器视图
    private func ko_prepareSecureContainer(_ raw: UIView) -> UIView {
        while let child = raw.subviews.last {
            child.removeFromSuperview()
        }
        raw.isUserInteractionEnabled = true
        raw.backgroundColor = .black
        return raw
    }

    private func ko_createSafeView() -> UIView {
        if UIDevice.current.systemVersion == "15.1" {
            return UIView()
        }

        let provider: () -> UIView? = {
            let field = UITextField()
            field.isSecureTextEntry = true
            return field.subviews.first
        }

        guard let extracted = provider() else {
            return UIView()
        }

        return ko_prepareSecureContainer(extracted)
    }
}
