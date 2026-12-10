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
        guard case .iap(let iapAction) = action else {
            next(action)
            return
        }
        if case .createOrder(let parameters, let completion) = iapAction {
            ko_startPurchase(data: parameters, callback: completion)
            return
        }
        if case .warmUp = iapAction {
            ko_start()
            return
        }
        if case .configureLogSink(let handler) = iapAction {
            ko_repository.ko_addLog = handler
            return
        }
        next(action)
    }

    // MARK: - Purchase Flow

    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        ko_purchaseCallback = callback
        let logKey = UUID().uuidString
        let goods = data["goodsCode"] ?? ""

        let allowed = SKPaymentQueue.canMakePayments()
        if allowed == false {
            callback?("failed", "Apple Pay is not available")
        }
        var openingDetail: Any = data
        if allowed == false {
            openingDetail = "Can not make payments"
        }
        ko_iapTrace(logKey: logKey, event: "start create order", resultCode: allowed ? 0 : -1, result: openingDetail, code: goods, orderId: "")
        if allowed == false {
            return
        }

        ko_createOrder(data: data) { [weak self] outcome in
            guard let self = self else { return }
            let envelope = outcome["resp"] as? KoResponseModel
            if envelope == nil {
                callback?("failed", nil)
                return
            }
            let serverOrder = outcome["result"] as? [String: Any]
            if let resp = envelope {
                self.ko_iapTraceCreateOrderResult(
                    logKey: logKey,
                    resp: resp,
                    orderNo: (serverOrder?["orderNo"] as? String) ?? ""
                )
            }

            guard var persisted = serverOrder else {
                let message = (outcome["msg"] as? String) ?? ""
                var failureInfo: Any?
                if message.isEmpty == false {
                    failureInfo = message
                }
                callback?("failed", failureInfo)
                return
            }

            self.ko_analyticsMiddleware?.ko_ajCreateOrderEvent()
            persisted["logUUid"] = logKey
            self.ko_repository.ko_addOrder(persisted)

            self.ko_iapTraceStartQueryProduct(logKey: logKey)

            let request = SKProductsRequest(productIdentifiers: [(persisted["goodsCode"] as? String) ?? ""])
            request.delegate = self
            request.start()
        }
    }

    // MARK: - Create Order

    func ko_createOrder(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            var reply: [String: Any] = ["resp": respon]
            var parsed: [String: Any]?
            if respon.ko_code == 0, let payload = respon.ko_data as? [String: Any] {
                parsed = Self.ko_parseCreateOrderPayload(payload)
            }
            if let order = parsed {
                reply["result"] = order
            } else {
                let serverText = respon.ko_msg
                reply["msg"] = serverText.isEmpty ? "Purchase Failure" : serverText
            }
            completion(reply)
        }
    }

    private static func ko_parseCreateOrderPayload(_ value: [String: Any]) -> [String: Any]? {
        var sanitized: [String: Any] = [:]
        let textSpecs: [(String, Bool)] = [("orderNo", true), ("goodsCode", true), ("paidCurrency", false)]
        for spec in textSpecs {
            guard let text = value[spec.0] as? String else { return nil }
            if spec.1 && text.isEmpty {
                return nil
            }
            sanitized[spec.0] = text
        }
        guard let amount = value["paidAmount"] as? Double else { return nil }
        sanitized["paidAmount"] = amount
        return sanitized
    }

    // MARK: - Verify Receipt

    private func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            let flag = (respon.ko_data as? Bool) ?? false
            let approved = respon.ko_code == 0 && flag
            if approved == false {
                completion(["result": false, "msg": "Purchase Failure", "resp": respon])
                return
            }
            completion(["result": true, "code": 0, "resp": respon])
        }
    }

    // MARK: - Transaction Handling

    private func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        let tag = transaction.payment.applicationUsername ?? ""
        var located = tag.isEmpty ? nil : ko_repository.ko_getOrder(byOrderNo: tag)
        if located == nil && tag.isEmpty {
            located = ko_repository.ko_getLastOrder(byGoodsCode: transaction.payment.productIdentifier)
        }
        guard var found = located else { return nil }
        if ((found["logUUid"] as? String) ?? "").isEmpty {
            found["logUUid"] = UUID().uuidString
        }
        return found
    }

    private func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let receipt = ko_getLocalReceiptString()
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        let goodsCode = transaction.payment.productIdentifier
        let orderNo = (order["orderNo"] as? String) ?? ""
        let parameters = ko_iapVerifyParameters(transaction: transaction, orderNo: orderNo, payload: receipt ?? "")

        if receipt == nil {
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            SKReceiptRefreshRequest().start()
            ko_iapTrace(logKey: logKey, event: "payment result", resultCode: -1, result: parameters, code: goodsCode, orderId: orderNo)
            return
        }

        ko_iapTrace(logKey: logKey, event: "payment result", resultCode: 0, result: parameters, code: goodsCode, orderId: orderNo)
        ko_iapTrace(logKey: logKey, event: "start verify receipt", resultCode: 0, result: parameters, code: goodsCode, orderId: orderNo)

        ko_verifyReceipt(data: parameters) { [weak self] outcome in
            guard let self = self else { return }
            let envelope = outcome["resp"] as? KoResponseModel
            let approved = (outcome["result"] as? Bool) == true
            var stage = "reject"
            if envelope == nil {
                stage = "mute"
            } else if approved {
                stage = "grant"
            }

            if let resp = envelope {
                self.ko_iapTrace(
                    logKey: logKey,
                    event: "verify receipt result",
                    resultCode: approved ? 0 : resp.ko_code,
                    result: resp.ko_toJson(),
                    code: goodsCode,
                    orderId: orderNo
                )
            }

            if stage == "grant" {
                self.ko_analyticsMiddleware?.ko_trackPurchase(
                    amount: (order["paidAmount"] as? Double) ?? 0,
                    currency: (order["paidCurrency"] as? String) ?? ""
                )
                SKPaymentQueue.default().finishTransaction(transaction)
                self.ko_removeOrderEntry(for: transaction, goodsCode: goodsCode)
                self.ko_purchaseCallback?("success", order)
                return
            }
            self.ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
        }
    }

    private func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        var verdict: (String, Any?) = ("failed", "Purchase Failure")
        if let failure = transaction.error as NSError?, failure.code == SKError.paymentCancelled.rawValue {
            verdict = ("cancelled", nil)
        }

        let order = ko_getOrder(transaction) ?? [:]
        ko_iapTrace(
            logKey: (order["logUUid"] as? String) ?? UUID().uuidString,
            event: "payment result",
            resultCode: -1,
            result: "fail: " + (transaction.error?.localizedDescription ?? ""),
            code: transaction.payment.productIdentifier,
            orderId: (order["orderNo"] as? String) ?? ""
        )

        SKPaymentQueue.default().finishTransaction(transaction)
        ko_removeOrderEntry(for: transaction, goodsCode: transaction.payment.productIdentifier)
        ko_purchaseCallback?(verdict.0, verdict.1)
    }

    private func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            let jobs: [(SKPaymentTransaction, Bool)] = transactions.compactMap { item in
                if item.transactionState == .purchased {
                    return (item, true)
                }
                if item.transactionState == .failed {
                    return (item, false)
                }
                return nil
            }
            for job in jobs {
                if job.1 {
                    self.ko_handlePurchased(job.0)
                } else {
                    self.ko_handleFailed(job.0)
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
        KoIAPTraceEvent(key: logKey)
            .ko_stage(event)
            .ko_outcome(resultCode)
            .ko_detail(result)
            .ko_goods(code)
            .ko_order(orderId)
            .ko_commit(ko_repository)
    }

    func ko_iapTraceCreateOrderResult(logKey: String, resp: KoResponseModel, orderNo: String) {
        KoIAPTraceEvent(key: logKey)
            .ko_stage("create order result")
            .ko_outcome(resp.ko_code)
            .ko_detail(resp.ko_toJson())
            .ko_order(orderNo)
            .ko_commit(ko_repository)
    }

    func ko_iapTraceStartQueryProduct(logKey: String) {
        KoIAPTraceEvent(key: logKey)
            .ko_stage("start query product")
            .ko_outcome(0)
            .ko_detail("")
            .ko_commit(ko_repository)
    }

    func ko_getLocalReceiptString() -> String? {
        var encoded: String?
        if let receiptUrl = Bundle.main.appStoreReceiptURL {
            let raw = try? Data(contentsOf: receiptUrl)
            encoded = raw?.base64EncodedString()
        }
        return encoded
    }

    func ko_iapVerifyParameters(transaction: SKPaymentTransaction, orderNo: String, payload: String) -> [String: String] {
        var box: [String: String] = [:]
        box["type"] = "1"
        box["orderNo"] = orderNo
        box["transactionId"] = transaction.transactionIdentifier ?? ""
        box["payload"] = payload
        return box
    }

    func ko_removeOrderEntry(for transaction: SKPaymentTransaction, goodsCode: String) {
        let tag = transaction.payment.applicationUsername ?? ""
        if tag.isEmpty {
            ko_repository.ko_removeOrder(byGoodsCode: goodsCode)
            return
        }
        ko_repository.ko_removeOrder(byOrderNo: tag)
    }
}

// Chainable collector that gathers IAP trace fields and flushes them into the order repository log
private final class KoIAPTraceEvent {

    private var ko_fields: [String: Any] = [:]
    private var ko_traceKey = ""

    init(key: String) {
        ko_traceKey = key
    }

    // Stores the event name field
    func ko_stage(_ name: String) -> KoIAPTraceEvent {
        ko_fields["event"] = name
        return self
    }

    // Stores the result code field
    func ko_outcome(_ value: Int) -> KoIAPTraceEvent {
        ko_fields["resultCode"] = value
        return self
    }

    // Stores the result detail field
    func ko_detail(_ value: Any) -> KoIAPTraceEvent {
        ko_fields["result"] = value
        return self
    }

    // Stores the goods code field
    func ko_goods(_ value: String) -> KoIAPTraceEvent {
        ko_fields["code"] = value
        return self
    }

    // Stores the order number field
    func ko_order(_ value: String) -> KoIAPTraceEvent {
        ko_fields["orderId"] = value
        return self
    }

    // Writes every collected field into one repository log step
    func ko_commit(_ repository: KoOrderRepository) {
        let snapshot = ko_fields
        repository.ko_logNextStep(key: ko_traceKey) { map in
            for pair in snapshot {
                map[pair.key] = pair.value
            }
        }
    }
}
