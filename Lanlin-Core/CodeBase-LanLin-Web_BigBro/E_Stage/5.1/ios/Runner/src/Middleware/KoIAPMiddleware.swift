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
        } else if case .warmUp = iapAction {
            ko_start()
        } else if case .configureLogSink(let handler) = iapAction {
            ko_repository.ko_addLog = handler
        } else {
            next(action)
        }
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

        var ctx: [String: Any] = ["logKey": logKey]
        if let cb = callback {
            ctx["cb"] = cb
        }
        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            self.ko_advancePurchaseWithOrder(result, context: ctx)
        }
    }

    // MARK: - Create Order

    func ko_createOrder(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            let parsed: [String: Any]? = {
                guard respon.ko_code == 0 else { return nil }
                guard let value = respon.ko_data as? [String: Any] else { return nil }
                return Self.ko_parseCreateOrderPayload(value)
            }()
            if let order = parsed {
                completion(["result": order, "resp": respon])
            } else {
                let msg = respon.ko_msg.isEmpty ? "Purchase Failure" : respon.ko_msg
                completion(["msg": msg, "resp": respon])
            }
        }
    }

    private static func ko_parseCreateOrderPayload(_ value: [String: Any]) -> [String: Any]? {
        var accumulated: [String: Any] = [:]
        guard let orderNo = value["orderNo"] as? String, !orderNo.isEmpty else { return nil }
        accumulated["orderNo"] = orderNo
        guard let goodsCode = value["goodsCode"] as? String, !goodsCode.isEmpty else { return nil }
        accumulated["goodsCode"] = goodsCode
        guard let paidAmount = value["paidAmount"] as? Double else { return nil }
        accumulated["paidAmount"] = paidAmount
        guard let paidCurrency = value["paidCurrency"] as? String else { return nil }
        accumulated["paidCurrency"] = paidCurrency
        return accumulated
    }

    // MARK: - Verify Receipt

    private func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            let verified = respon.ko_code == 0 && (respon.ko_data as? Bool) == true
            if verified {
                completion(["result": true, "code": 0, "resp": respon])
            } else {
                completion(["result": false, "msg": "Purchase Failure", "resp": respon])
            }
        }
    }

    // MARK: - Transaction Handling

    private func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        let username = transaction.payment.applicationUsername
        let hasUsername = username != nil && !username!.isEmpty
        let resolved = hasUsername
            ? ko_repository.ko_getOrder(byOrderNo: username!)
            : ko_repository.ko_getLastOrder(byGoodsCode: transaction.payment.productIdentifier)

        guard var order = resolved else { return nil }
        if (order["logUUid"] as? String)?.isEmpty != false {
            order["logUUid"] = UUID().uuidString
        }
        return order
    }

    private func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        var ctx: [String: Any] = [:]
        ctx["logKey"] = (order["logUUid"] as? String) ?? UUID().uuidString
        ctx["goodsCode"] = transaction.payment.productIdentifier
        ctx["orderNo"] = (order["orderNo"] as? String) ?? ""
        ctx["order"] = order

        let params = ko_iapVerifyParameters(transaction: transaction, orderNo: ctx["orderNo"] as! String, payload: "")
        ctx["params"] = params

        ko_buildReceiptPayload(transaction, context: ctx)
    }

    private func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        let productId = transaction.payment.productIdentifier
        let orderNo = (order["orderNo"] as? String) ?? ""

        ko_iapTrace(
            logKey: logKey,
            event: "payment result",
            resultCode: -1,
            result: "fail: " + (transaction.error?.localizedDescription ?? ""),
            code: productId,
            orderId: orderNo
        )

        SKPaymentQueue.default().finishTransaction(transaction)
        ko_removeOrderEntry(for: transaction, goodsCode: productId)

        let outcome = ko_categorizeTransactionError(transaction)
        ko_purchaseCallback?(outcome.0, outcome.1)
    }

    private func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            transactions.forEach { transaction in
                let state = transaction.transactionState
                if state == .purchased {
                    self.ko_handlePurchased(transaction)
                } else if state == .failed {
                    self.ko_handleFailed(transaction)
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

    // 处理服务端创建订单的响应并发起商品查询
    func ko_advancePurchaseWithOrder(_ result: [String: Any], context: [String: Any]) {
        let logKey = (context["logKey"] as? String) ?? ""
        let callback = context["cb"] as? (String, Any?) -> Void

        guard let resp = result["resp"] as? KoResponseModel else {
            callback?("failed", nil)
            return
        }
        let serverOrder = result["result"] as? [String: Any]
        ko_iapTraceCreateOrderResult(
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

        ko_analyticsMiddleware?.ko_ajCreateOrderEvent()
        var persisted = order
        persisted["logUUid"] = logKey
        ko_repository.ko_addOrder(persisted)
        ko_iapTraceStartQueryProduct(logKey: logKey)

        let code = (order["goodsCode"] as? String) ?? ""
        let request = SKProductsRequest(productIdentifiers: [code])
        request.delegate = self
        request.start()
    }

    // 获取本地凭证并推进到验证阶段
    func ko_buildReceiptPayload(_ transaction: SKPaymentTransaction, context: [String: Any]) {
        let logKey = context["logKey"] as! String
        let goodsCode = context["goodsCode"] as! String
        let orderNo = context["orderNo"] as! String
        var params = context["params"] as! [String: String]

        guard let payload = ko_getLocalReceiptString() else {
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            SKReceiptRefreshRequest().start()
            ko_iapTrace(logKey: logKey, event: "payment result", resultCode: -1, result: params, code: goodsCode, orderId: orderNo)
            return
        }

        params["payload"] = payload
        ko_iapTrace(logKey: logKey, event: "payment result", resultCode: 0, result: params, code: goodsCode, orderId: orderNo)
        ko_iapTrace(logKey: logKey, event: "start verify receipt", resultCode: 0, result: params, code: goodsCode, orderId: orderNo)

        var updatedCtx = context
        updatedCtx["params"] = params
        ko_concludeVerification(transaction, context: updatedCtx)
    }

    // 执行服务端凭证验证并完成交易
    func ko_concludeVerification(_ transaction: SKPaymentTransaction, context: [String: Any]) {
        let logKey = context["logKey"] as! String
        let goodsCode = context["goodsCode"] as! String
        let orderNo = context["orderNo"] as! String
        let order = context["order"] as! [String: Any]
        let params = context["params"] as! [String: String]

        ko_verifyReceipt(data: params) { [weak self] result in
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

    // 根据交易错误类型判定回调状态
    func ko_categorizeTransactionError(_ transaction: SKPaymentTransaction) -> (String, Any?) {
        if let error = transaction.error as NSError?, error.code == SKError.paymentCancelled.rawValue {
            return ("cancelled", nil)
        }
        return ("failed", "Purchase Failure")
    }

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
        guard let receiptUrl = Bundle.main.appStoreReceiptURL else { return nil }
        guard let data = try? Data(contentsOf: receiptUrl) else { return nil }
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
        let username = transaction.payment.applicationUsername
        let hasOrderNo = username != nil && !username!.isEmpty
        if hasOrderNo {
            ko_repository.ko_removeOrder(byOrderNo: username!)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: goodsCode)
        }
    }
}
