import Foundation
import UIKit
import MBProgressHUD

public class KoHUDAdapter {

    private static var ko_activeHUD: MBProgressHUD?

    static func ko_show() {
        DispatchQueue.main.async {
            if let old = ko_activeHUD {
                old.hide(animated: false)
                ko_activeHUD = nil
            }
            guard let window = ko_topWindow() else { return }
            let hud = MBProgressHUD.showAdded(to: window, animated: true)
            hud.bezelView.style = .solidColor
            hud.bezelView.backgroundColor = UIColor.black.withAlphaComponent(0.8)
            hud.contentColor = .white
            hud.backgroundView.style = .solidColor
            hud.backgroundView.backgroundColor = UIColor.black.withAlphaComponent(0.3)
            ko_activeHUD = hud
        }
    }

    static func ko_dismiss() {
        DispatchQueue.main.async {
            if let hud = ko_activeHUD {
                hud.hide(animated: true)
                ko_activeHUD = nil
            }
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
            if let old = ko_activeHUD {
                old.hide(animated: false)
                ko_activeHUD = nil
            }
            guard let window = ko_topWindow() else { return }
            let hud = MBProgressHUD.showAdded(to: window, animated: true)
            hud.mode = .customView
            if #available(iOS 13.0, *) {
                let config = UIImage.SymbolConfiguration(pointSize: 30, weight: .medium)
                hud.customView = UIImageView(image: UIImage(systemName: icon, withConfiguration: config))
            }
            hud.label.text = text
            hud.label.numberOfLines = 0
            hud.bezelView.style = .solidColor
            hud.bezelView.backgroundColor = UIColor.black.withAlphaComponent(0.8)
            hud.contentColor = .white
            hud.backgroundView.style = .solidColor
            hud.backgroundView.backgroundColor = UIColor.black.withAlphaComponent(0.3)
            hud.minShowTime = 1.0
            hud.hide(animated: true, afterDelay: 2.0)
            ko_activeHUD = hud
        }
    }

    private static func ko_topWindow() -> UIWindow? {
        if #available(iOS 13.0, *) {
            return UIApplication.shared.connectedScenes
                .compactMap { $0 as? UIWindowScene }
                .flatMap { $0.windows }
                .last { $0.isKeyWindow } ?? UIApplication.shared.connectedScenes
                .compactMap { $0 as? UIWindowScene }
                .flatMap { $0.windows }
                .last
        }
        return nil
    }
}
