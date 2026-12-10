import Foundation

struct KoAppState {
    var ko_authState = KoAuthState()
    var ko_configState = KoConfigState()
    var ko_webState = KoWebState()
    var ko_iapState = KoIAPState()
    var ko_analyticsState = KoAnalyticsState()
}

struct KoAuthState {
    var ko_isLoggedIn: Bool = false
    var ko_userId: String = ""
    var ko_token: String = ""
    var ko_isNewUser: Bool = false

    /// 重置会话状态
    mutating func ko_resetSession() {
        let blank = KoAuthState()
        ko_isLoggedIn = blank.ko_isLoggedIn
        ko_userId = blank.ko_userId
        ko_token = blank.ko_token
        ko_isNewUser = blank.ko_isNewUser
    }
}

struct KoConfigState {
    var ko_configLoaded: Bool = false
    var ko_strategyLoaded: Bool = false
    var ko_encKey: String = ""

    /// 检查所有配置是否就绪
    var ko_isAllReady: Bool {
        guard ko_configLoaded else { return false }
        guard ko_strategyLoaded else { return false }
        return ko_encKey.count > 0
    }
}

struct KoWebState {
    var ko_isInWeb: Bool = false
    var ko_didMoveToMain: Bool = false
    var ko_didFinishLoad: Bool = false
}

struct KoIAPStatus: Equatable {
    private var ko_code: Int

    private init(_ code: Int) {
        ko_code = code
    }

    static var idle: KoIAPStatus { KoIAPStatus(0) }
    static var creating: KoIAPStatus { KoIAPStatus(1) }
    static var purchasing: KoIAPStatus { KoIAPStatus(2) }
    static var verifying: KoIAPStatus { KoIAPStatus(3) }
    static var completed: KoIAPStatus { KoIAPStatus(4) }
    static var failed: KoIAPStatus { KoIAPStatus(5) }

    static func == (lhs: KoIAPStatus, rhs: KoIAPStatus) -> Bool {
        return lhs.ko_code == rhs.ko_code
    }
}

struct KoIAPState {
    var ko_status: KoIAPStatus = .idle
}

struct KoAnalyticsState {
    var ko_registered: Bool = false
    var ko_adjustReady: Bool = false
}
