import Foundation
import StoreKit

public class KoIAPMiddleware: NSObject, KoMiddlewareProtocol, SKPaymentTransactionObserver, SKProductsRequestDelegate, SKPaymentQueueDelegate {

    var ko_purchaseCallback: ((String, Any?) -> Void)?
    private let ko_repository: KoOrderRepository
    private let ko_network: KoNetworkMiddleware
    var ko_analyticsMiddleware: KoAnalyticsMiddleware?
    private lazy var ko_transactionHandlers: [Int: (SKPaymentTransaction) -> Void] = ko_buildTransactionHandlers()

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
        if case .iap(let iapAction) = action, ko_processIAPAction(iapAction) {
            return
        }
        next(action)
    }

    /// Dispatches recognized IAP sub-actions to their handlers
    private func ko_processIAPAction(_ action: KoIAPAction) -> Bool {
        if case .createOrder(let parameters, let completion) = action {
            ko_startPurchase(data: parameters, callback: completion)
            return true
        }
        if case .warmUp = action {
            ko_start()
            return true
        }
        if case .configureLogSink(let handler) = action {
            ko_repository.ko_addLog = handler
            return true
        }
        return false
    }

    // MARK: - Purchase Flow

    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        ko_purchaseCallback = callback
        let logKey = UUID().uuidString
        let goodsCode = data["goodsCode"] ?? ""

        if !SKPaymentQueue.canMakePayments() {
            callback?("failed", "Apple Pay is not available")
            ko_iapTrace(logKey: logKey, event: "start create order", resultCode: -1, result: "Can not make payments", code: goodsCode, orderId: "")
            return
        }

        ko_iapTrace(logKey: logKey, event: "start create order", resultCode: 0, result: data, code: goodsCode, orderId: "")

        ko_createOrder(data: data) { [weak self] result in
            var merged = result
            merged["_logKey"] = logKey
            self?.ko_onOrderCreated(merged)
        }
    }

    /// Processes server order creation result and initiates product query
    private func ko_onOrderCreated(_ info: [String: Any]) {
        let logKey = (info["_logKey"] as? String) ?? ""
        let resp = info["resp"] as? KoResponseModel
        let serverOrder = info["result"] as? [String: Any]

        if resp == nil {
            ko_purchaseCallback?("failed", nil)
            return
        }
        ko_iapTraceCreateOrderResult(
            logKey: logKey,
            resp: resp!,
            orderNo: (serverOrder?["orderNo"] as? String) ?? ""
        )

        if serverOrder == nil {
            if let msg = info["msg"] as? String, !msg.isEmpty {
                ko_purchaseCallback?("failed", msg)
            } else {
                ko_purchaseCallback?("failed", nil)
            }
            return
        }

        ko_analyticsMiddleware?.ko_ajCreateOrderEvent()
        var persisted = serverOrder!
        persisted["logUUid"] = logKey
        ko_repository.ko_addOrder(persisted)
        ko_iapTraceStartQueryProduct(logKey: logKey)
        ko_requestProduct((serverOrder!["goodsCode"] as? String) ?? "")
    }

    /// Creates and starts an App Store product information request
    private func ko_requestProduct(_ identifier: String) {
        let request = SKProductsRequest(productIdentifiers: [identifier])
        request.delegate = self
        request.start()
    }

    // MARK: - Create Order

    func ko_createOrder(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            var output: [String: Any] = ["resp": respon]
            let valid = respon.ko_isSuccess()
            let rawData = valid ? (respon.ko_data as? [String: Any]) : nil
            let parsed = rawData != nil ? Self.ko_parseCreateOrderPayload(rawData!) : nil
            if parsed != nil {
                output["result"] = parsed!
            } else {
                output["msg"] = respon.ko_msg.isEmpty ? "Purchase Failure" : respon.ko_msg
            }
            completion(output)
        }
    }

    private static func ko_parseCreateOrderPayload(_ value: [String: Any]) -> [String: Any]? {
        let validators: [(String, (Any) -> Bool)] = [
            ("orderNo", { ($0 as? String)?.isEmpty == false }),
            ("goodsCode", { ($0 as? String)?.isEmpty == false }),
            ("paidAmount", { $0 is Double }),
            ("paidCurrency", { $0 is String })
        ]
        for (field, check) in validators {
            if value[field] == nil || !check(value[field]!) {
                return nil
            }
        }
        return [
            "orderNo": value["orderNo"]!,
            "goodsCode": value["goodsCode"]!,
            "paidAmount": value["paidAmount"]!,
            "paidCurrency": value["paidCurrency"]!
        ]
    }

    // MARK: - Verify Receipt

    private func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            let verified = respon.ko_isSuccess() && (respon.ko_data as? Bool) == true
            var output: [String: Any] = ["resp": respon]
            output["result"] = verified
            if verified {
                output["code"] = 0
            } else {
                output["msg"] = "Purchase Failure"
            }
            completion(output)
        }
    }

    // MARK: - Transaction Handling

    private func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        let username = transaction.payment.applicationUsername ?? ""
        let productId = transaction.payment.productIdentifier
        let resolved = username.isEmpty
            ? ko_repository.ko_getLastOrder(byGoodsCode: productId)
            : ko_repository.ko_getOrder(byOrderNo: username)
        if var mutable = resolved {
            if (mutable["logUUid"] as? String ?? "").isEmpty {
                mutable["logUUid"] = UUID().uuidString
            }
            return mutable
        }
        return nil
    }

    private func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        let goodsCode = transaction.payment.productIdentifier
        let orderNo = (order["orderNo"] as? String) ?? ""
        var parameters = ko_iapVerifyParameters(transaction: transaction, orderNo: orderNo, payload: "")

        let receipt = ko_getLocalReceiptString()
        if receipt == nil {
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            SKReceiptRefreshRequest().start()
            ko_iapTrace(logKey: logKey, event: "payment result", resultCode: -1, result: parameters, code: goodsCode, orderId: orderNo)
            return
        }

        parameters["payload"] = receipt!
        ko_iapTrace(logKey: logKey, event: "payment result", resultCode: 0, result: parameters, code: goodsCode, orderId: orderNo)
        ko_iapTrace(logKey: logKey, event: "start verify receipt", resultCode: 0, result: parameters, code: goodsCode, orderId: orderNo)

        let verifyContext: [String: Any] = [
            "order": order,
            "logKey": logKey,
            "goodsCode": goodsCode,
            "orderNo": orderNo,
            "transaction": transaction
        ]
        ko_verifyReceipt(data: parameters) { [weak self] result in
            var combined = verifyContext
            combined["verifyResult"] = result
            self?.ko_onReceiptVerified(combined)
        }
    }

    /// Handles receipt verification outcome and finalizes the purchase lifecycle
    private func ko_onReceiptVerified(_ context: [String: Any]) {
        let verifyResult = (context["verifyResult"] as? [String: Any]) ?? [:]
        let order = (context["order"] as? [String: Any]) ?? [:]
        let logKey = (context["logKey"] as? String) ?? ""
        let goodsCode = (context["goodsCode"] as? String) ?? ""
        let orderNo = (context["orderNo"] as? String) ?? ""
        let transaction = context["transaction"] as! SKPaymentTransaction

        let resp = verifyResult["resp"] as? KoResponseModel
        if resp == nil {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
            return
        }
        let ok = (verifyResult["result"] as? Bool) == true
        ko_iapTrace(
            logKey: logKey,
            event: "verify receipt result",
            resultCode: ok ? 0 : resp!.ko_code,
            result: resp!.ko_toJson(),
            code: goodsCode,
            orderId: orderNo
        )

        if !ok {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
            return
        }
        let paidAmount = (order["paidAmount"] as? Double) ?? 0
        let paidCurrency = (order["paidCurrency"] as? String) ?? ""
        ko_analyticsMiddleware?.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_removeOrderEntry(for: transaction, goodsCode: goodsCode)
        ko_purchaseCallback?("success", order)
    }

    private func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        let productId = transaction.payment.productIdentifier

        let status: String
        let detail: Any?
        if (transaction.error as NSError?)?.code == SKError.paymentCancelled.rawValue {
            status = "cancelled"
            detail = nil
        } else {
            status = "failed"
            detail = "Purchase Failure"
        }

        ko_iapTrace(
            logKey: logKey,
            event: "payment result",
            resultCode: -1,
            result: "fail: " + (transaction.error?.localizedDescription ?? ""),
            code: productId,
            orderId: (order["orderNo"] as? String) ?? ""
        )
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_removeOrderEntry(for: transaction, goodsCode: productId)
        ko_purchaseCallback?(status, detail)
    }

    private func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            transactions.forEach { txn in
                self.ko_transactionHandlers[txn.transactionState.rawValue]?(txn)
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

    /// Builds transaction state to handler mapping table
    func ko_buildTransactionHandlers() -> [Int: (SKPaymentTransaction) -> Void] {
        [
            SKPaymentTransactionState.purchased.rawValue: { [weak self] txn in self?.ko_handlePurchased(txn) },
            SKPaymentTransactionState.failed.rawValue: { [weak self] txn in self?.ko_handleFailed(txn) }
        ]
    }
}
