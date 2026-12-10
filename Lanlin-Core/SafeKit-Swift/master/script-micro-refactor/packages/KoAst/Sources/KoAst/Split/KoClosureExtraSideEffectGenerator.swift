import Foundation

enum KoClosureExtraSideEffectChannel: CaseIterable {
    case userDefaults
    case notification
    case fileManager

    var label: String {
        switch self {
        case .userDefaults: return "UserDefaults"
        case .notification: return "NotificationCenter"
        case .fileManager: return "FileManager"
        }
    }

    static func from(groupID: String) -> KoClosureExtraSideEffectChannel? {
        guard let first = groupID.first else { return nil }
        switch first {
        case "C": return .userDefaults
        case "N": return .notification
        case "F": return .fileManager
        default: return nil
        }
    }
}

enum KoClosureExtraSideEffectGenerator {
    /// closure 副作用存储键前缀（如 `_toJsonSerialize`）
    static func underscoredKey(_ closureName: String) -> String {
        closureName.hasPrefix("_") ? closureName : "_" + closureName
    }

    /// 模板未命中时，随机选一种副作用通道生成语句
    static func fallbackLines(
        closureName: String,
        paramName: String,
        typeText: String,
        rng: inout KoSeededRNG
    ) -> [String] {
        let channels = rng.shuffled(KoClosureExtraSideEffectChannel.allCases)
        for channel in channels {
            let lines = linesFor(
                channel: channel,
                closureName: closureName,
                paramName: paramName,
                typeText: typeText,
                rng: &rng
            )
            if !lines.isEmpty { return lines }
        }
        return userDefaultsLines(closureName: closureName, paramName: paramName, typeText: typeText)
    }

    private static func linesFor(
        channel: KoClosureExtraSideEffectChannel,
        closureName: String,
        paramName: String,
        typeText: String,
        rng: inout KoSeededRNG
    ) -> [String] {
        switch channel {
        case .userDefaults:
            return userDefaultsLines(closureName: closureName, paramName: paramName, typeText: typeText)
        case .notification:
            return notificationLines(closureName: closureName, paramName: paramName, typeText: typeText, rng: &rng)
        case .fileManager:
            return fileManagerLines(closureName: closureName, paramName: paramName, typeText: typeText)
        }
    }

    private static func userDefaultsLines(closureName: String, paramName: String, typeText: String) -> [String] {
        let key = "\"" + underscoredKey(closureName) + "\""
        let p = paramName
        switch typeText {
        case "String":
            return [
                "let _udKey = " + key,
                "if !" + p + ".isEmpty {",
                "    UserDefaults.standard.set(" + p + ", forKey: _udKey)",
                "}",
            ]
        case "Bool":
            return [
                "let _udKey = " + key,
                "if UserDefaults.standard.object(forKey: _udKey) == nil {",
                "    UserDefaults.standard.set(" + p + ", forKey: _udKey)",
                "}",
            ]
        case "CGFloat":
            return [
                "let _udKey = " + key,
                "if " + p + " >= 0 {",
                "    UserDefaults.standard.set(Double(" + p + "), forKey: _udKey)",
                "}",
            ]
        case "Double":
            return [
                "let _udKey = " + key,
                "if " + p + " >= 0 {",
                "    UserDefaults.standard.set(" + p + ", forKey: _udKey)",
                "}",
            ]
        default:
            return [
                "let _udKey = " + key,
                "if " + p + " >= 0 {",
                "    UserDefaults.standard.set(" + p + ", forKey: _udKey)",
                "}",
            ]
        }
    }

    /// 随机是否带 userInfo / object（String 参数可传 object）
    static func notificationLines(
        closureName: String,
        paramName: String,
        typeText: String,
        rng: inout KoSeededRNG
    ) -> [String] {
        let p = paramName
        let nameExpr = "Notification.Name(\"" + underscoredKey(closureName) + "\")"
        let includeUserInfo = rng.chance(50)
        let useObject = typeText == "String" && rng.chance(30)
        let postLine: String

        if useObject, includeUserInfo {
            postLine = "NotificationCenter.default.post(name: _ncName, object: " + p
                + ", userInfo: [\"v\": " + p + "])"
        } else if useObject {
            postLine = "NotificationCenter.default.post(name: _ncName, object: " + p + ", userInfo: nil)"
        } else if includeUserInfo {
            if rng.chance(50) {
                postLine = "NotificationCenter.default.post(name: _ncName, object: nil, userInfo: [\"v\": " + p + "])"
            } else {
                let key = "\"" + underscoredKey(closureName) + "\""
                postLine = "NotificationCenter.default.post(name: _ncName, object: nil, userInfo: [" + key + ": " + p + "])"
            }
        } else {
            postLine = "NotificationCenter.default.post(name: _ncName, object: nil, userInfo: nil)"
        }

        return [
            "let _ncName = " + nameExpr,
            postLine,
        ]
    }

    private static func fileManagerLines(closureName: String, paramName: String, typeText: String) -> [String] {
        let pathKey = "\"" + underscoredKey(closureName) + "\" + \".mark\""
        let p = paramName
        switch typeText {
        case "String":
            return [
                "let _markPath = FileManager.default.temporaryDirectory.appendingPathComponent(" + pathKey + ")",
                "try? " + p + ".write(to: _markPath, atomically: true, encoding: .utf8)",
                "try? FileManager.default.removeItem(at: _markPath)",
            ]
        default:
            return [
                "let _markPath = FileManager.default.temporaryDirectory.appendingPathComponent(" + pathKey + ")",
                "let _markText = String(describing: " + p + ")",
                "try? _markText.write(to: _markPath, atomically: true, encoding: .utf8)",
                "try? FileManager.default.removeItem(at: _markPath)",
            ]
        }
    }
}
