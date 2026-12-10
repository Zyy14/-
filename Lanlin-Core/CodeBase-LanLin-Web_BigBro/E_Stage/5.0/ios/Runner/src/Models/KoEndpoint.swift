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
        let baseProviders: [KoEndpoint: () -> String] = [
            .logLiveChat: { KoApp.default.ko_log }
        ]
        let base = baseProviders[self]?() ?? KoApp.default.ko_app
        return base + rawValue
    }

    func ko_selectEncryptionKey(resolvedURL: String) -> String {
        let usesHostKey = self == .getConfig
        guard usesHostKey else {
            return KoApp.default.ko_encKey
        }
        return URL(string: resolvedURL)?.host ?? ""
    }

    static func ko_fromPath(_ path: String) -> KoEndpoint? {
        return KoEndpoint.allCases.reduce(nil as KoEndpoint?) { found, endpoint in
            found ?? (path.contains(endpoint.rawValue) ? endpoint : nil)
        }
    }
}

extension KoEndpoint: CaseIterable {}
