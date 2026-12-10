import Foundation

/// `NotificationCenter.removeObserver` 须与 regroup 后 `addObserver` 的 target 一致，不能假定 `self`/`KoKernel.ko_shared`。
enum KoRegroupNotificationObserverRepair {
    private static let notificationHandler = "ko_objc_webOnNotification"

    static func repair(_ text: String, regroupPlan: KoRegroupPlan? = nil) -> String {
        guard let target = resolveTarget(regroupPlan: regroupPlan, text: text) else {
            return text
        }
        var result = text
        for stale in staleObserverTargets {
            result = result.replacingOccurrences(
                of: "NotificationCenter.default.removeObserver(\(stale))",
                with: "NotificationCenter.default.removeObserver(\(target))"
            )
        }
        return result
    }

    static func resolveTarget(regroupPlan: KoRegroupPlan?, text: String) -> String? {
        if let route = regroupPlan?.objcMethodRouting[notificationHandler] {
            return route.targetAccessPath
        }
        return inferTarget(from: text)
    }

    /// 从同文件/同方法体里已改写的 `addObserver(...ko_objc_webOnNotification...)` 推断 target。
    static func inferTarget(from text: String) -> String? {
        guard text.contains("addObserver"), text.contains(notificationHandler) else { return nil }
        guard let regex = try? NSRegularExpression(
            pattern: #"addObserver\(\s*([\s\S]*?)\s*,\s*selector:\s*#selector\([\s\S]*?ko_objc_webOnNotification"#,
            options: []
        ) else { return nil }
        let ns = text as NSString
        guard let match = regex.firstMatch(in: text, range: NSRange(location: 0, length: ns.length)),
              match.numberOfRanges > 1,
              let range = Range(match.range(at: 1), in: text)
        else { return nil }
        let target = String(text[range])
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .components(separatedBy: .whitespacesAndNewlines)
            .last?
            .trimmingCharacters(in: .whitespaces)
        return target?.isEmpty == false ? target : nil
    }

    private static let staleObserverTargets = [
        "self",
        "kernel",
        "KoKernel.ko_shared",
    ]
}
