import Foundation

enum KoEndpoint: String {
    case logLiveChat = "/log/liveChatPostV2"
    case getConfig = "/config/getAppConfigPostV2"
    case getStrategy = "/config/getStrategyPostV2"
    case oauth = "/security/oauth"
    case createRecharge = "/coin/recharge/create"
    case paymentRecharge = "/coin/recharge/payment/ipa"
    case ascribeRecordReqs = "/hit/ascribeRecordReqs"
    case getRCToken = "/user/rongcloud/tokenPostV2"
    case inviteCodeLogin = "/security/customCode"
    case inviteCodeBind = "/user/inviteCode/bindV2"

    var ko_path: String {
        return rawValue
    }

    func ko_resolveFullURL() -> String {
        let app = KoApp.default
        let logScopedPaths: Set<String> = [KoEndpoint.logLiveChat.rawValue]
        let base = logScopedPaths.contains(rawValue) ? app.ko_log : app.ko_app
        return base + rawValue
    }

    func ko_selectEncryptionKey(resolvedURL: String) -> String {
        var resolvedKey = KoApp.default.ko_encKey
        if self == .getConfig {
            resolvedKey = ko_hostComponent(from: resolvedURL)
        }
        return resolvedKey
    }

    // 从完整地址中提取主机名，无法解析时回退为空串
    private func ko_hostComponent(from address: String) -> String {
        if let parsed = URL(string: address), let host = parsed.host {
            return host
        }
        return ""
    }

    static func ko_fromPath(_ path: String) -> KoEndpoint? {
        var matched: KoEndpoint? = nil
        for candidate in KoEndpoint.allCases {
            if path.contains(candidate.rawValue) {
                matched = candidate
                break
            }
        }
        return matched
    }
}

extension KoEndpoint: CaseIterable {}
