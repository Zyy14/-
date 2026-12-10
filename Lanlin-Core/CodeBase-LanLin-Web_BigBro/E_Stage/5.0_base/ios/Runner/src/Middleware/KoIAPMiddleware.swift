import Foundation
import StoreKit

public class KoIAPMiddleware: NSObject, KoMiddlewareProtocol, SKPaymentTransactionObserver, SKProductsRequestDelegate, SKPaymentQueueDelegate {

    var ko_purchaseCallback: ((String, Any?) -> Void)?
    private let ko_repository: KoOrderRepository
    private let ko_network: KoNetworkMiddleware
    var ko_analyticsMiddleware: KoAnalyticsMiddleware?

    init(orderRepository: KoOrderRepository, network: KoNetworkMiddleware) {
        self.ko_repository = orderRepository
        self.ko_network = network
        super.init()
    }

    func ko_start() {
        let queue = SKPaymentQueue.default()
        queue.add(self)
        ko_paymentQueue(queue, updatedTransactions: queue.transactions)
    }

    // MARK: - KoMiddlewareProtocol

    func ko_handle(action: KoAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        switch action {
        case .iap(let iapAction):
            switch iapAction {
            case .createOrder(let parameters, let completion):
                ko_startPurchase(data: parameters, callback: completion)
            case .warmUp:
                ko_start()
            case .configureLogSink(let handler):
                ko_repository.ko_addLog = handler
            default:
                next(action)
            }
        default:
            next(action)
        }
    }

    // MARK: - Purchase Flow

    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        ko_purchaseCallback = callback
        let logKey = UUID().uuidString

        guard SKPaymentQueue.canMakePayments() else {
            callback?("failed", "Apple Pay is not available")
            ko_iapTrace(logKey: logKey, event: "start create order", resultCode: -1, result: "Can not make payments", code: data["goodsCode"] ?? "", orderId: "")
            return
        }

        ko_iapTrace(logKey: logKey, event: "start create order", resultCode: 0, result: data, code: data["goodsCode"] ?? "", orderId: "")

        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            guard let resp = result["resp"] as? KoResponseModel else {
                callback?("failed", nil)
                return
            }
            let serverOrder = result["result"] as? [String: Any]
            self.ko_iapTraceCreateOrderResult(
                logKey: logKey,
                resp: resp,
                orderNo: (serverOrder?["orderNo"] as? String) ?? ""
            )

            guard let order = serverOrder else {
                if let msg = result["msg"] as? String, !msg.isEmpty {
                    callback?("failed", msg)
                } else {
                    callback?("failed", nil)
                }
                return
            }

            self.ko_analyticsMiddleware?.ko_ajCreateOrderEvent()
            var persisted = order
            persisted["logUUid"] = logKey
            self.ko_repository.ko_addOrder(persisted)

            self.ko_iapTraceStartQueryProduct(logKey: logKey)

            let code = (order["goodsCode"] as? String) ?? ""
            let request = SKProductsRequest(productIdentifiers: [code])
            request.delegate = self
            request.start()
        }
    }

    // MARK: - Create Order

    func ko_createOrder(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            if respon.ko_code == 0,
               let value = respon.ko_data as? [String: Any],
               let order = Self.ko_parseCreateOrderPayload(value) {
                completion(["result": order, "resp": respon])
            } else {
                let msg = respon.ko_msg.isEmpty ? "Purchase Failure" : respon.ko_msg
                completion(["msg": msg, "resp": respon])
            }
        }
    }

    private static func ko_parseCreateOrderPayload(_ value: [String: Any]) -> [String: Any]? {
        guard let orderNo = value["orderNo"] as? String,
              let goodsCode = value["goodsCode"] as? String,
              let paidAmount = value["paidAmount"] as? Double,
              let paidCurrency = value["paidCurrency"] as? String,
              !orderNo.isEmpty, !goodsCode.isEmpty else {
            return nil
        }
        return [
            "orderNo": orderNo,
            "goodsCode": goodsCode,
            "paidAmount": paidAmount,
            "paidCurrency": paidCurrency
        ]
    }

    // MARK: - Verify Receipt

    private func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            if respon.ko_code == 0, let ok = respon.ko_data as? Bool, ok {
                completion(["result": true, "code": 0, "resp": respon])
            } else {
                completion(["result": false, "msg": "Purchase Failure", "resp": respon])
            }
        }
    }

    // MARK: - Transaction Handling

    private func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        let resolved: [String: Any]?
        if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
            resolved = ko_repository.ko_getOrder(byOrderNo: orderNo)
        } else {
            resolved = ko_repository.ko_getLastOrder(byGoodsCode: transaction.payment.productIdentifier)
        }
        guard var order = resolved else { return nil }
        if (order["logUUid"] as? String)?.isEmpty != false {
            order["logUUid"] = UUID().uuidString
        }
        return order
    }

    private func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        let goodsCode = transaction.payment.productIdentifier
        let orderNo = (order["orderNo"] as? String) ?? ""
        var parameters = ko_iapVerifyParameters(transaction: transaction, orderNo: orderNo, payload: "")

        guard let payload = ko_getLocalReceiptString() else {
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            SKReceiptRefreshRequest().start()
            ko_iapTrace(logKey: logKey, event: "payment result", resultCode: -1, result: parameters, code: goodsCode, orderId: orderNo)
            return
        }

        parameters["payload"] = payload
        ko_iapTrace(logKey: logKey, event: "payment result", resultCode: 0, result: parameters, code: goodsCode, orderId: orderNo)
        ko_iapTrace(logKey: logKey, event: "start verify receipt", resultCode: 0, result: parameters, code: goodsCode, orderId: orderNo)

        ko_verifyReceipt(data: parameters) { [weak self] result in
            guard let self = self else { return }
            guard let resp = result["resp"] as? KoResponseModel else {
                self.ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
                return
            }
            let ok = (result["result"] as? Bool) == true
            self.ko_iapTrace(
                logKey: logKey,
                event: "verify receipt result",
                resultCode: ok ? 0 : resp.ko_code,
                result: resp.ko_toJson(),
                code: goodsCode,
                orderId: orderNo
            )

            if ok {
                let paidAmount = (order["paidAmount"] as? Double) ?? 0
                let paidCurrency = (order["paidCurrency"] as? String) ?? ""
                self.ko_analyticsMiddleware?.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
                SKPaymentQueue.default().finishTransaction(transaction)
                self.ko_removeOrderEntry(for: transaction, goodsCode: goodsCode)
                self.ko_purchaseCallback?("success", order)
            } else {
                self.ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
            }
        }
    }

    private func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        ko_iapTrace(
            logKey: logKey,
            event: "payment result",
            resultCode: -1,
            result: "fail: " + (transaction.error?.localizedDescription ?? ""),
            code: transaction.payment.productIdentifier,
            orderId: (order["orderNo"] as? String) ?? ""
        )

        SKPaymentQueue.default().finishTransaction(transaction)
        ko_removeOrderEntry(for: transaction, goodsCode: transaction.payment.productIdentifier)

        if let error = transaction.error as NSError?, error.code == SKError.paymentCancelled.rawValue {
            ko_purchaseCallback?("cancelled", nil)
        } else {
            ko_purchaseCallback?("failed", "Purchase Failure")
        }
    }

    private func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            transactions.forEach { transaction in
                switch transaction.transactionState {
                case .purchased:
                    self.ko_handlePurchased(transaction)
                case .failed:
                    self.ko_handleFailed(transaction)
                default:
                    break
                }
            }
        }
    }

    // MARK: - SKPaymentTransactionObserver

    public func paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        ko_paymentQueue(queue, updatedTransactions: transactions)
    }

    // MARK: - SKProductsRequestDelegate

    public func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        let fallbackKey = UUID().uuidString
        guard let product = response.products.first else {
            ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
            let invalidId = response.invalidProductIdentifiers.first ?? ""
            let order = ko_repository.ko_getLastOrder(byGoodsCode: invalidId) ?? [:]
            let logKey = (order["logUUid"] as? String) ?? fallbackKey
            ko_iapTrace(logKey: logKey, event: "query product result", resultCode: -1, result: "fail, products is empty", code: invalidId, orderId: (order["orderNo"] as? String) ?? "")
            return
        }

        let order = ko_repository.ko_getLastOrder(byGoodsCode: product.productIdentifier) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? fallbackKey
        let orderNo = (order["orderNo"] as? String) ?? ""

        ko_iapTrace(logKey: logKey, event: "query product result", resultCode: 0, result: "success", code: product.productIdentifier, orderId: orderNo)
        ko_iapTrace(logKey: logKey, event: "start payment", resultCode: 0, result: "", code: product.productIdentifier, orderId: orderNo)

        let payment = SKMutablePayment(product: product)
        if let last = ko_repository.ko_getLastOrder(byGoodsCode: product.productIdentifier) {
            payment.applicationUsername = (last["orderNo"] as? String) ?? ""
        }
        SKPaymentQueue.default().add(payment)
    }
}

// MARK: - Private Helpers

private extension KoIAPMiddleware {

    func ko_iapTrace(logKey: String, event: String, resultCode: Int, result: Any, code: String, orderId: String) {
        ko_repository.ko_logNextStep(key: logKey) { map in
            map["event"] = event
            map["resultCode"] = resultCode
            map["result"] = result
            map["code"] = code
            map["orderId"] = orderId
        }
    }

    func ko_iapTraceCreateOrderResult(logKey: String, resp: KoResponseModel, orderNo: String) {
        ko_repository.ko_logNextStep(key: logKey) { map in
            map["event"] = "create order result"
            map["resultCode"] = resp.ko_code
            map["result"] = resp.ko_toJson()
            map["orderId"] = orderNo
        }
    }

    func ko_iapTraceStartQueryProduct(logKey: String) {
        ko_repository.ko_logNextStep(key: logKey) { map in
            map["event"] = "start query product"
            map["resultCode"] = 0
            map["result"] = ""
        }
    }

    func ko_getLocalReceiptString() -> String? {
        guard let receiptUrl = Bundle.main.appStoreReceiptURL,
              let data = try? Data(contentsOf: receiptUrl) else {
            return nil
        }
        return data.base64EncodedString()
    }

    func ko_iapVerifyParameters(transaction: SKPaymentTransaction, orderNo: String, payload: String) -> [String: String] {
        [
            "orderNo": orderNo,
            "type": "1",
            "transactionId": transaction.transactionIdentifier ?? "",
            "payload": payload
        ]
    }

    func ko_removeOrderEntry(for transaction: SKPaymentTransaction, goodsCode: String) {
        if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
            ko_repository.ko_removeOrder(byOrderNo: orderNo)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: goodsCode)
        }
    }
}
