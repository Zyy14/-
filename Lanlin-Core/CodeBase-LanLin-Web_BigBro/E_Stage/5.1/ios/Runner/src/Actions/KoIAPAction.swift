import Foundation

enum KoIAPAction {
    case warmUp
    case createOrder(parameters: [String: String], completion: ((String, Any?) -> Void)?)
    case startPayment(productId: String)
    case purchased(productId: String, transactionId: String?, orderNo: String)
    case verifyReceipt(parameters: [String: String])
    case complete(order: [String: Any])
    case failed(message: String)
    case cancelled
    case configureLogSink(handler: (String) -> Void)
}
