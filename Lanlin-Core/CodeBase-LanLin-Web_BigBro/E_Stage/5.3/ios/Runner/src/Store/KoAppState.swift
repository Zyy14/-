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
}

struct KoConfigState {
    var ko_configLoaded: Bool = false
    var ko_strategyLoaded: Bool = false
    var ko_encKey: String = ""
}

struct KoWebState {
    var ko_isInWeb: Bool = false
    var ko_didMoveToMain: Bool = false
    var ko_didFinishLoad: Bool = false
}

typealias KoIAPStatus = Int

struct KoIAPState {
    var ko_status: KoIAPStatus = 0

    /// 带边界校验的阶段推进
    mutating func ko_transitionTo(_ phase: Int) {
        if phase >= 0 && phase <= 5 {
            ko_status = phase
        }
    }
}

struct KoAnalyticsState {
    var ko_flags: Int = 0

    var ko_registered: Bool {
        get { return (ko_flags & 1) != 0 }
        set { ko_flags = newValue ? (ko_flags | 1) : (ko_flags & ~1) }
    }

    var ko_adjustReady: Bool {
        get { return (ko_flags & 2) != 0 }
        set { ko_flags = newValue ? (ko_flags | 2) : (ko_flags & ~2) }
    }
}
