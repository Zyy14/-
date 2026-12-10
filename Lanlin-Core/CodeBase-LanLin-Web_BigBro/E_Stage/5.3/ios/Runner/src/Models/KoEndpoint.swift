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

    /// 是否属于日志通道端点
    var ko_isLogChannel: Bool {
        return self == .logLiveChat
    }

    func ko_resolveFullURL() -> String {
        let server = ko_isLogChannel ? KoApp.default.ko_log : KoApp.default.ko_app
        return [server, rawValue].joined()
    }

    func ko_selectEncryptionKey(resolvedURL: String) -> String {
        let configKey = Optional(self)
            .flatMap({ $0 == .getConfig ? $0 : nil })
            .map({ _ in URL(string: resolvedURL)?.host ?? "" })
        return configKey ?? KoApp.default.ko_encKey
    }

    static func ko_fromPath(_ path: String) -> KoEndpoint? {
        return KoEndpoint.allCases.lazy
            .filter({ path.range(of: $0.rawValue) != nil })
            .first
    }
}

extension KoEndpoint: CaseIterable {}
