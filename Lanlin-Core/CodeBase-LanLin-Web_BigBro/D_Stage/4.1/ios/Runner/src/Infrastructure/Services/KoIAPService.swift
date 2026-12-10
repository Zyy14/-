// lanlin内购类

import Foundation
import StoreKit

/// 购买流程上下文，聚合一次购买会话的关键字段
private struct KoPurchaseContext {
    var logKey: String
    var goodsCode: String
    var orderNo: String
    var order: [String: Any]
}

public class KoIAPService: NSObject, SKPaymentQueueDelegate {

    var ko_purchaseCallback: ((String, Any?) -> Void)?

    fileprivate let ko_repository: KoOrderRepository
    fileprivate let ko_analyticsService: KoAnalyticsManager
    fileprivate let ko_networkClient: KoNetworkClient

    public init(orderRepository: KoOrderRepository, analytics: KoAnalyticsManager, networkClient: KoNetworkClient) {
        self.ko_repository = orderRepository
        self.ko_analyticsService = analytics
        self.ko_networkClient = networkClient
        super.init()
    }

    func ko_start() {
        /* 原实现保留：
        let queue = SKPaymentQueue.default()
        queue.add(self)
        ko_paymentQueue(queue, updatedTransactions: queue.transactions)
        */
        let queue = SKPaymentQueue.default()
        [{ queue.add(self) }, { self.ko_paymentQueue(queue, updatedTransactions: queue.transactions) }]
            .forEach { $0() }
    }

    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        /* 原实现保留：
        ko_purchaseCallback = callback
        let logKey = UUID().uuidString
        guard SKPaymentQueue.canMakePayments() else {
            callback?("failed", "Apple Pay is not available")
            ...
            return
        }
        ko_iapTrace(...)
        ko_createOrder(data: data) { ... }
        */
        ko_purchaseCallback = callback
        let logKey = UUID().uuidString
        let goodsCode = data["goodsCode"] ?? ""

        let canPay = SKPaymentQueue.canMakePayments()
        let handlers: [Bool: () -> Void] = [
            false: { [weak self] in
                callback?("failed", "Apple Pay is not available")
                self?.ko_iapTrace(logKey: logKey, event: "start create order", resultCode: -1, result: "Can not make payments", code: goodsCode, orderId: "")
            },
            true: { [weak self] in
                guard let self = self else { return }
                self.ko_iapTrace(logKey: logKey, event: "start create order", resultCode: 0, result: data, code: goodsCode, orderId: "")
                self.ko_createOrder(data: data) { [weak self] result in
                    self?.ko_handleCreateOrderResult(result, logKey: logKey, callback: callback)
                }
            }
        ]
        handlers[canPay]?()
    }

    fileprivate func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        /* 原实现保留：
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
        */
        let username = transaction.payment.applicationUsername
        let resolvedOrder: [String: Any]? = (username.flatMap { $0.isEmpty ? nil : $0 }).map {
            ko_repository.ko_getOrder(byOrderNo: $0)
        } ?? ko_repository.ko_getLastOrder(byGoodsCode: transaction.payment.productIdentifier)

        guard var order = resolvedOrder else { return nil }
        let existingKey = order["logUUid"] as? String
        order["logUUid"] = (existingKey?.isEmpty == false) ? existingKey! : UUID().uuidString
        return order
    }

    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        /* 原实现保留：
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        ...
        guard let payload = ko_getLocalReceiptString() else { ... return }
        ...
        ko_verifyReceipt(data: parameters) { ... }
        */
        let order = ko_getOrder(transaction) ?? [:]
        let ctx = KoPurchaseContext(
            logKey: (order["logUUid"] as? String) ?? UUID().uuidString,
            goodsCode: transaction.payment.productIdentifier,
            orderNo: (order["orderNo"] as? String) ?? "",
            order: order
        )
        var parameters = ko_iapVerifyParameters(transaction: transaction, orderNo: ctx.orderNo, payload: "")

        guard let payload = ko_getLocalReceiptString() else {
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            SKReceiptRefreshRequest().start()
            ko_iapTrace(logKey: ctx.logKey, event: "payment result", resultCode: -1, result: parameters, code: ctx.goodsCode, orderId: ctx.orderNo)
            return
        }

        parameters["payload"] = payload
        ko_iapTrace(logKey: ctx.logKey, event: "payment result", resultCode: 0, result: parameters, code: ctx.goodsCode, orderId: ctx.orderNo)
        ko_iapTrace(logKey: ctx.logKey, event: "start verify receipt", resultCode: 0, result: parameters, code: ctx.goodsCode, orderId: ctx.orderNo)

        ko_verifyReceipt(data: parameters) { [weak self] result in
            self?.ko_handleVerifyReceiptResult(result, context: ctx, transaction: transaction)
        }
    }

    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        /* 原实现保留：
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = ...
        ko_iapTrace(...)
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_removeOrderEntry(...)
        if error.code == SKError.paymentCancelled { callback?("cancelled", nil) }
        else { callback?("failed", "Purchase Failure") }
        */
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

        let nsError = transaction.error as NSError?
        let isCancelled = nsError?.code == SKError.paymentCancelled.rawValue
        let resultTuple: (String, Any?) = isCancelled ? ("cancelled", nil) : ("failed", "Purchase Failure")
        ko_purchaseCallback?(resultTuple.0, resultTuple.1)
    }

    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        /* 原实现保留：
        DispatchQueue.main.async {
            transactions.forEach { transaction in
                switch transaction.transactionState {
                case .purchased: self.ko_handlePurchased(transaction)
                case .failed: self.ko_handleFailed(transaction)
                default: break
                }
            }
        }
        */
        let stateHandlers: [SKPaymentTransactionState: (SKPaymentTransaction) -> Void] = [
            .purchased: { [weak self] t in self?.ko_handlePurchased(t) },
            .failed: { [weak self] t in self?.ko_handleFailed(t) }
        ]
        DispatchQueue.main.async {
            transactions.forEach { transaction in
                stateHandlers[transaction.transactionState]?(transaction)
            }
        }
    }
}

// MARK: - 私有辅助（日志 / 参数 / 订单清理）

private extension KoIAPService {

    func ko_iapTrace(logKey: String, event: String, resultCode: Int, result: Any, code: String, orderId: String) {
        /* 原实现保留：
        ko_repository.ko_logNextStep(key: logKey) { map in
            map["event"] = event
            map["resultCode"] = resultCode
            map["result"] = result
            map["code"] = code
            map["orderId"] = orderId
        }
        */
        let fields: [(String, Any)] = [
            ("event", event), ("resultCode", resultCode),
            ("result", result), ("code", code), ("orderId", orderId)
        ]
        ko_repository.ko_logNextStep(key: logKey) { map in
            fields.forEach { map[$0.0] = $0.1 }
        }
    }

    /// 与旧版一致：仅写 event / resultCode / result / orderId，不写 `code`。
    func ko_iapTraceCreateOrderResult(logKey: String, resp: KoNetworkResponse, orderNo: String) {
        ko_repository.ko_logNextStep(key: logKey) { map in
            map["event"] = "create order result"
            map["resultCode"] = resp.ko_code
            map["result"] = resp.ko_toJson()
            map["orderId"] = orderNo
        }
    }

    /// 与旧版一致：仅写三步字段。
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
        /* 原实现保留：
        if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
            ko_repository.ko_removeOrder(byOrderNo: orderNo)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: goodsCode)
        }
        */
        let username = transaction.payment.applicationUsername
        let removeAction: () -> Void = (username.flatMap { $0.isEmpty ? nil : $0 }).map { no in
            { self.ko_repository.ko_removeOrder(byOrderNo: no) }
        } ?? { self.ko_repository.ko_removeOrder(byGoodsCode: goodsCode) }
        removeAction()
    }

    /// 处理创建订单回调结果
    func ko_handleCreateOrderResult(_ result: [String: Any], logKey: String, callback: ((String, Any?) -> Void)?) {
        guard let resp = result["resp"] as? KoNetworkResponse else {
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
            let msg = result["msg"] as? String
            callback?("failed", (msg?.isEmpty == false) ? msg : nil)
            return
        }

        ko_analyticsService.ko_ajCreateOrderEvent()
        var persisted = order
        persisted["logUUid"] = logKey
        ko_repository.ko_addOrder(persisted)
        ko_iapTraceStartQueryProduct(logKey: logKey)

        let code = (order["goodsCode"] as? String) ?? ""
        let request = SKProductsRequest(productIdentifiers: [code])
        request.delegate = self
        request.start()
    }

    /// 处理收据验证回调结果
    func ko_handleVerifyReceiptResult(_ result: [String: Any], context: KoPurchaseContext, transaction: SKPaymentTransaction) {
        guard let resp = result["resp"] as? KoNetworkResponse else {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
            return
        }
        let ok = (result["result"] as? Bool) == true
        ko_iapTrace(
            logKey: context.logKey,
            event: "verify receipt result",
            resultCode: ok ? 0 : resp.ko_code,
            result: resp.ko_toJson(),
            code: context.goodsCode,
            orderId: context.orderNo
        )

        guard ok else {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
            return
        }

        let paidAmount = (context.order["paidAmount"] as? Double) ?? 0
        let paidCurrency = (context.order["paidCurrency"] as? String) ?? ""
        ko_analyticsService.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_removeOrderEntry(for: transaction, goodsCode: context.goodsCode)
        ko_purchaseCallback?("success", context.order)
    }
}

extension KoIAPService: SKProductsRequestDelegate {
    public func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        /* 原实现保留：
        let fallbackKey = UUID().uuidString
        guard let product = response.products.first else {
            ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
            ...
            return
        }
        ...
        let payment = SKMutablePayment(product: product)
        ...
        SKPaymentQueue.default().add(payment)
        */
        let fallbackKey = UUID().uuidString

        guard let product = response.products.first else {
            ko_handleEmptyProductsResponse(response, fallbackKey: fallbackKey)
            return
        }

        let order = ko_repository.ko_getLastOrder(byGoodsCode: product.productIdentifier) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? fallbackKey
        let orderNo = (order["orderNo"] as? String) ?? ""

        [
            ("query product result", 0, "success" as Any),
            ("start payment", 0, "" as Any)
        ].forEach { event, code, result in
            ko_iapTrace(logKey: logKey, event: event, resultCode: code, result: result, code: product.productIdentifier, orderId: orderNo)
        }

        let payment = SKMutablePayment(product: product)
        if let last = ko_repository.ko_getLastOrder(byGoodsCode: product.productIdentifier) {
            payment.applicationUsername = (last["orderNo"] as? String) ?? ""
        }
        SKPaymentQueue.default().add(payment)
    }

    /// 处理 App Store 返回空商品列表的情况
    private func ko_handleEmptyProductsResponse(_ response: SKProductsResponse, fallbackKey: String) {
        ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
        let invalidId = response.invalidProductIdentifiers.first ?? ""
        let order = ko_repository.ko_getLastOrder(byGoodsCode: invalidId) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? fallbackKey
        ko_iapTrace(logKey: logKey, event: "query product result", resultCode: -1, result: "fail, products is empty", code: invalidId, orderId: (order["orderNo"] as? String) ?? "")
    }
}

extension KoIAPService: SKPaymentTransactionObserver {
    public func paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        ko_paymentQueue(queue, updatedTransactions: transactions)
    }
}

extension KoIAPService {

    func ko_createOrder(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        /* 原实现保留：
        ko_networkClient.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            if respon.ko_code == 0, let value = respon.ko_data as? [String: Any],
               let order = Self.ko_parseCreateOrderPayload(value) {
                completion(["result": order, "resp": respon])
            } else {
                let msg = respon.ko_msg.isEmpty ? "Purchase Failure" : respon.ko_msg
                completion(["msg": msg, "resp": respon])
            }
        }
        */
        ko_networkClient.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            let parsed = (respon.ko_code == 0)
                ? (respon.ko_data as? [String: Any]).flatMap { Self.ko_parseCreateOrderPayload($0) }
                : nil

            let resultMap: [String: Any] = parsed.map { ["result": $0, "resp": respon] }
                ?? ["msg": respon.ko_msg.isEmpty ? "Purchase Failure" : respon.ko_msg, "resp": respon]
            completion(resultMap)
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

    func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        /* 原实现保留：
        ko_networkClient.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            if respon.ko_code == 0, let ok = respon.ko_data as? Bool, ok {
                completion(["result": true, "code": 0, "resp": respon])
            } else {
                completion(["result": false, "msg": "Purchase Failure", "resp": respon])
            }
        }
        */
        ko_networkClient.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            let verified = respon.ko_code == 0 && (respon.ko_data as? Bool) == true
            let response: [String: Any] = verified
                ? ["result": true, "code": 0, "resp": respon]
                : ["result": false, "msg": "Purchase Failure", "resp": respon]
            completion(response)
        }
    }
}

extension KoIAPService: KoWebIapCheckoutPort {
    public func ko_warmInAppPurchaseStack() {
        ko_start()
    }

    public func ko_configureOrderJsonLogSink(_ handler: @escaping (String) -> Void) {
        ko_repository.ko_addLog = handler
    }

    public func ko_executePurchase(parameters: [String: String], completion: @escaping (String, Any?) -> Void) {
        ko_startPurchase(data: parameters, callback: completion)
    }
}
