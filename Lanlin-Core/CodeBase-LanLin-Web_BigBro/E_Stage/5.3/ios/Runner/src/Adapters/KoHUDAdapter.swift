import Foundation
import UIKit
import MBProgressHUD

public class KoHUDAdapter {

    private static var ko_activeHUD: MBProgressHUD?

    static func ko_show() {
        DispatchQueue.main.async {
            guard let hud = ko_beginHUD() else { return }
            ko_activeHUD = hud
        }
    }

    static func ko_dismiss() {
        DispatchQueue.main.async {
            ko_activeHUD?.hide(animated: true)
            ko_activeHUD = nil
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
            guard let hud = ko_beginHUD() else { return }
            hud.mode = .customView
            hud.customView = ko_symbolView(forName: icon)
            hud.label.text = text
            hud.label.numberOfLines = 0
            hud.minShowTime = 1.0
            hud.hide(animated: true, afterDelay: 2.0)
            ko_activeHUD = hud
        }
    }

    private static func ko_topWindow() -> UIWindow? {
        if #available(iOS 13.0, *) {
            let hostWindows = UIApplication.shared.connectedScenes
                .compactMap { $0 as? UIWindowScene }
                .reduce(into: [UIWindow]()) { collected, scene in
                    collected.append(contentsOf: scene.windows)
                }
            return hostWindows.last(where: { $0.isKeyWindow }) ?? hostWindows.last
        }
        return nil
    }

    // 复位旧浮层并在顶层窗口挂载一个已套用基础配色的 HUD 实例
    private static func ko_beginHUD() -> MBProgressHUD? {
        ko_activeHUD?.hide(animated: false)
        ko_activeHUD = nil
        guard let window = ko_topWindow() else { return nil }
        let hud = MBProgressHUD.showAdded(to: window, animated: true)
        let layers: [(MBBackgroundView, CGFloat)] = [
            (hud.bezelView, 0.8),
            (hud.backgroundView, 0.3)
        ]
        for (layer, opacity) in layers {
            layer.style = .solidColor
            layer.backgroundColor = UIColor.black.withAlphaComponent(opacity)
        }
        hud.contentColor = .white
        return hud
    }

    // 依据符号名生成图标视图，低于 iOS 13 时回退为空视图
    private static func ko_symbolView(forName name: String) -> UIView? {
        guard #available(iOS 13.0, *) else { return nil }
        let config = UIImage.SymbolConfiguration(pointSize: 30, weight: .medium)
        return UIImageView(image: UIImage(systemName: name, withConfiguration: config))
    }
}
