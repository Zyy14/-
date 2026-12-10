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
        switch self {
        case .logLiveChat:
            return KoApp.default.ko_log + rawValue
        default:
            return KoApp.default.ko_app + rawValue
        }
    }

    func ko_selectEncryptionKey(resolvedURL: String) -> String {
        switch self {
        case .getConfig:
            return URL(string: resolvedURL)?.host ?? ""
        default:
            return KoApp.default.ko_encKey
        }
    }

    static func ko_fromPath(_ path: String) -> KoEndpoint? {
        return KoEndpoint.allCases.first { path.contains($0.rawValue) }
    }
}

extension KoEndpoint: CaseIterable {}
