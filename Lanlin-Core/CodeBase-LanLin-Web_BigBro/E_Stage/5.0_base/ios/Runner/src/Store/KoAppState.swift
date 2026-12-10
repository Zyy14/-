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
    var ko_registered: Bool = false
    var ko_adjustReady: Bool = false
}
