import Foundation

struct KoAppState {
    var ko_authState = KoAuthState()
    var ko_configState = KoConfigState()
    var ko_webState = KoWebState()
    var ko_iapState = KoIAPState()
    var ko_analyticsState = KoAnalyticsState()
}

struct KoAuthState {
    var ko_isLoggedIn: Bool
    var ko_userId: String
    var ko_token: String
    var ko_isNewUser: Bool

    init() {
        let base = KoAuthState.ko_pristineFields()
        ko_isLoggedIn = base.0
        ko_userId = base.1
        ko_token = base.2
        ko_isNewUser = base.3
    }

    // 汇总未建立会话时鉴权切片应有的初始字段取值
    private static func ko_pristineFields() -> (Bool, String, String, Bool) {
        return (false, "", "", false)
    }
}

struct KoConfigState {
    var ko_configLoaded: Bool
    var ko_strategyLoaded: Bool
    var ko_encKey: String

    init() {
        let pendingBootstrap = true
        ko_configLoaded = !pendingBootstrap
        ko_strategyLoaded = !pendingBootstrap
        ko_encKey = ""
    }
}

struct KoWebState {
    var ko_isInWeb: Bool
    var ko_didMoveToMain: Bool
    var ko_didFinishLoad: Bool

    init() {
        let gates = Array(repeating: false, count: 3)
        ko_isInWeb = gates[0]
        ko_didMoveToMain = gates[1]
        ko_didFinishLoad = gates[2]
    }
}

enum KoIAPStatus {
    case idle
    case creating
    case purchasing
    case verifying
    case completed
    case failed
}

struct KoIAPState {
    var ko_status: KoIAPStatus = .idle
}

struct KoAnalyticsState {
    var ko_registered: Bool
    var ko_adjustReady: Bool

    init() {
        (ko_registered, ko_adjustReady) = (false, false)
    }
}
