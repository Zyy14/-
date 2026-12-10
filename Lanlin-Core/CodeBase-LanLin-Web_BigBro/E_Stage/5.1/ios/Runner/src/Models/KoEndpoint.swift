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

    /// 根据端点类型解析服务根地址
    private var ko_serviceRoot: String {
        if case .logLiveChat = self {
            return KoApp.default.ko_log
        }
        return KoApp.default.ko_app
    }

    func ko_resolveFullURL() -> String {
        return ko_serviceRoot.appending(rawValue)
    }

    func ko_selectEncryptionKey(resolvedURL: String) -> String {
        if case .getConfig = self {
            let components = URLComponents(string: resolvedURL)
            return components?.host ?? ""
        }
        return KoApp.default.ko_encKey
    }

    static func ko_fromPath(_ path: String) -> KoEndpoint? {
        var result: KoEndpoint?
        for endpoint in KoEndpoint.allCases {
            if path.range(of: endpoint.rawValue) != nil {
                result = endpoint
                break
            }
        }
        return result
    }
}

extension KoEndpoint: CaseIterable {}
