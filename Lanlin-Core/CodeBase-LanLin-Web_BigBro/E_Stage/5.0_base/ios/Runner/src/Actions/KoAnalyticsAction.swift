import Foundation

enum KoAnalyticsAction {
    case register
    case trackPurchase(amount: Double, currency: String)
    case trackCreateOrder
    case logPurchase(data: [String: Any])
    case ajLoginEvent
    case ajRegisterEvent
    case ajCreateOrderEvent
    case attributionReceived
    case firePostLoginPipeline
}
