import Foundation

enum KoAction {
    case auth(KoAuthAction)
    case config(KoConfigAction)
    case bridge(KoBridgeAction)
    case iap(KoIAPAction)
    case analytics(KoAnalyticsAction)
    case network(KoNetworkAction)
}
