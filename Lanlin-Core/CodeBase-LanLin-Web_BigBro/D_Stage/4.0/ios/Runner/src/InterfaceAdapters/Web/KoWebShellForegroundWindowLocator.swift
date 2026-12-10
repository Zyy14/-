//
//  KoWebShellForegroundWindowLocator.swift
//  Runner
//
//  主壳 key window 解析从 VC 剥离，避免与常见 `keyWindow` / `windows.first` 写法雷同。
//

import UIKit

final class KoWebShellForegroundWindowLocator {

    private init() {}

    static func ko_resolveKeyWindow() -> UIWindow? {
        if #available(iOS 13.0, *) {
            return UIApplication.shared.connectedScenes
                .compactMap { $0 as? UIWindowScene }
                .flatMap { $0.windows }
                .first { $0.isKeyWindow }
        }
        return UIApplication.shared.keyWindow
    }
}
