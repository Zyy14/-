import Foundation
import UIKit
import MBProgressHUD

public class KoHUDAdapter {

    private static var ko_activeHUD: MBProgressHUD?

    static func ko_show() {
        DispatchQueue.main.async {
            ko_activeHUD.map { $0.hide(animated: false) }
            ko_activeHUD = nil
            guard let window = ko_topWindow() else { return }
            let hud = MBProgressHUD.showAdded(to: window, animated: true)
            ko_applyBaseStyle(to: hud)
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
        let params: [String: Any] = ["text": status, "icon": "info.circle"]
        ko_presentTextHUD(params)
    }

    static func ko_showError(withStatus status: String) {
        let iconName = ko_resolveIcon(forType: "error")
        ko_showText(status, icon: iconName)
    }

    // MARK: - Private

    /// 解析提示类型对应的 SF Symbol 图标名
    private static func ko_resolveIcon(forType type: String) -> String {
        let table: [String: String] = ["error": "xmark.circle", "info": "info.circle"]
        return table[type] ?? "info.circle"
    }

    /// 将基础遮罩样式应用到 HUD 实例
    private static func ko_applyBaseStyle(to hud: MBProgressHUD) {
        hud.bezelView.style = .solidColor
        hud.bezelView.backgroundColor = UIColor.black.withAlphaComponent(0.8)
        hud.contentColor = .white
        hud.backgroundView.style = .solidColor
        hud.backgroundView.backgroundColor = UIColor.black.withAlphaComponent(0.3)
    }

    /// 通过字典参数容器驱动文字 HUD 展示
    private static func ko_presentTextHUD(_ params: [String: Any]) {
        guard let text = params["text"] as? String,
              let icon = params["icon"] as? String else { return }
        ko_showText(text, icon: icon)
    }

    private static func ko_showText(_ text: String, icon: String) {
        DispatchQueue.main.async {
            ko_activeHUD.map { $0.hide(animated: false) }
            ko_activeHUD = nil
            guard let window = ko_topWindow() else { return }
            let hud = MBProgressHUD.showAdded(to: window, animated: true)
            hud.mode = .customView
            let makeIconView: () -> UIView? = {
                guard #available(iOS 13.0, *) else { return nil }
                let config = UIImage.SymbolConfiguration(pointSize: 30, weight: .medium)
                return UIImageView(image: UIImage(systemName: icon, withConfiguration: config))
            }
            hud.customView = makeIconView()
            hud.label.text = text
            hud.label.numberOfLines = 0
            ko_applyBaseStyle(to: hud)
            hud.minShowTime = 1.0
            hud.hide(animated: true, afterDelay: 2.0)
            ko_activeHUD = hud
        }
    }

    private static func ko_topWindow() -> UIWindow? {
        guard #available(iOS 13.0, *) else { return nil }
        let allWindows = UIApplication.shared.connectedScenes
            .compactMap { $0 as? UIWindowScene }
            .flatMap { $0.windows }
        return allWindows.last(where: { $0.isKeyWindow }) ?? allWindows.last
    }
}
