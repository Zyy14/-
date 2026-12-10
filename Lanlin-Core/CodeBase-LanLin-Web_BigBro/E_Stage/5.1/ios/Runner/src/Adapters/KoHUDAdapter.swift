import Foundation
import UIKit
import MBProgressHUD

extension MBProgressHUD {
    // 统一深色半透明视觉样式
    func ko_applyDarkOverlay() {
        [bezelView, backgroundView].forEach { $0.style = .solidColor }
        bezelView.backgroundColor = UIColor.black.withAlphaComponent(0.8)
        backgroundView.backgroundColor = UIColor.black.withAlphaComponent(0.3)
        contentColor = .white
    }
}

public class KoHUDAdapter {

    private static var ko_activeHUD: MBProgressHUD?

    static func ko_show() {
        DispatchQueue.main.async {
            var result: MBProgressHUD?
            defer { ko_activeHUD = result }
            ko_activeHUD?.hide(animated: false)
            guard let window = ko_topWindow() else { return }
            let hud = MBProgressHUD.showAdded(to: window, animated: true)
            hud.ko_applyDarkOverlay()
            result = hud
        }
    }

    static func ko_dismiss() {
        DispatchQueue.main.async {
            guard let target = ko_activeHUD else { return }
            ko_activeHUD = nil
            target.hide(animated: true)
        }
    }

    static func ko_showInfo(withStatus status: String) {
        ko_showText(status, icon: "info.circle")
    }

    static func ko_showError(withStatus status: String) {
        ko_showText(status, icon: "xmark.circle")
    }

    // MARK: - Private

    private static func ko_showText(_ text: String, icon: String) {
        DispatchQueue.main.async {
            let previous = ko_activeHUD
            ko_activeHUD = nil
            previous?.hide(animated: false)
            guard let window = ko_topWindow() else { return }
            let hud = MBProgressHUD.showAdded(to: window, animated: true)
            hud.ko_applyDarkOverlay()
            hud.minShowTime = 1.0
            hud.mode = .customView
            var iconView: UIView?
            if #available(iOS 13.0, *) {
                iconView = UIImageView(
                    image: UIImage(
                        systemName: icon,
                        withConfiguration: UIImage.SymbolConfiguration(pointSize: 30, weight: .medium)
                    )
                )
            }
            hud.customView = iconView
            hud.label.text = text
            hud.label.numberOfLines = 0
            hud.hide(animated: true, afterDelay: 2.0)
            ko_activeHUD = hud
        }
    }

    private static func ko_topWindow() -> UIWindow? {
        if #available(iOS 13.0, *) {
            var keyTarget: UIWindow?
            var fallback: UIWindow?
            for scene in UIApplication.shared.connectedScenes {
                guard let ws = scene as? UIWindowScene else { continue }
                for w in ws.windows {
                    fallback = w
                    if w.isKeyWindow {
                        keyTarget = w
                    }
                }
            }
            return keyTarget ?? fallback
        }
        return nil
    }
}
