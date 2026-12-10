import Foundation
import UIKit

enum KoBridgeAction {
    case enableEdgePan(enable: Bool, leftEdge: Bool)
    case didMoveToMainPage
    case newTppClose
    case openVipService
    case recharge
    case logout
    case openAppBrowser(url: URL)
    case openLink(url: URL)
    case logPurchase(data: [String: Any])
    case openAppStoreReview
    case openAppSettings
    case updateCoins
    case openInternalWeb(data: [String: String])
    case updateLanguage(code: String)
    case openAppPurchase(data: [String: Any])
    case callNativeAction(action: String, param: [String: Any])
}
