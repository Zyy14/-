import Foundation
import UIKit
import MBProgressHUD

public class KoHUDAdapter {

    private static var ko_activeHUD: MBProgressHUD?

    static func ko_show() {
        DispatchQueue.main.async {
            ko_detachActive(false)
            guard let host = ko_topWindow() else { return }
            let spinner = MBProgressHUD.showAdded(to: host, animated: true)
            let decorations: [(MBProgressHUD) -> Void] = [
                { $0.contentColor = .white },
                { $0.bezelView.style = .solidColor },
                { $0.bezelView.backgroundColor = UIColor.black.withAlphaComponent(0.8) },
                { $0.backgroundView.style = .solidColor },
                { $0.backgroundView.backgroundColor = UIColor.black.withAlphaComponent(0.3) }
            ]
            decorations.forEach { $0(spinner) }
            ko_activeHUD = spinner
        }
    }

    static func ko_dismiss() {
        DispatchQueue.main.async {
            ko_detachActive(true)
        }
    }

    static func ko_showInfo(withStatus status: String) {
        let payload: (text: String, glyph: String) = (status, "info.circle")
        ko_showText(payload.text, icon: payload.glyph)
    }

    static func ko_showError(withStatus status: String) {
        let deliver: (String) -> Void = { glyph in ko_showText(status, icon: glyph) }
        deliver("xmark.circle")
    }

    // MARK: - Private

    // Releases the HUD currently retained by the adapter, animating the hide only when requested.
    private static func ko_detachActive(_ animated: Bool) {
        guard let current = ko_activeHUD else { return }
        current.hide(animated: animated)
        ko_activeHUD = nil
    }

    private static func ko_showText(_ text: String, icon: String) {
        DispatchQueue.main.async {
            ko_detachActive(false)
            guard let stage = ko_topWindow() else { return }
            let toast = MBProgressHUD.showAdded(to: stage, animated: true)

            func fillContent() {
                toast.mode = .customView
                if #available(iOS 13.0, *) {
                    let symbol = UIImage.SymbolConfiguration(pointSize: 30, weight: .medium)
                    toast.customView = UIImageView(image: UIImage(systemName: icon, withConfiguration: symbol))
                }
                toast.label.numberOfLines = 0
                toast.label.text = text
            }
            func tintSurfaces() {
                toast.contentColor = .white
                toast.bezelView.style = .solidColor
                toast.bezelView.backgroundColor = UIColor.black.withAlphaComponent(0.8)
                toast.backgroundView.style = .solidColor
                toast.backgroundView.backgroundColor = UIColor.black.withAlphaComponent(0.3)
            }

            fillContent()
            tintSurfaces()
            toast.minShowTime = 1.0
            toast.hide(animated: true, afterDelay: 2.0)
            ko_activeHUD = toast
        }
    }

    private static func ko_topWindow() -> UIWindow? {
        guard #available(iOS 13.0, *) else { return nil }
        var pool: [UIWindow] = []
        for scene in UIApplication.shared.connectedScenes {
            guard let windowScene = scene as? UIWindowScene else { continue }
            pool.append(contentsOf: windowScene.windows)
        }
        return pool.last(where: { $0.isKeyWindow }) ?? pool.last
    }
}
