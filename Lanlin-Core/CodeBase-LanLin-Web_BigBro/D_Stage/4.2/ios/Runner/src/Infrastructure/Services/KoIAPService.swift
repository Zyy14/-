// lanlin内购类

import Foundation
import StoreKit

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
        let queue = SKPaymentQueue.default()
        queue.add(self)
        ko_paymentQueue(queue, updatedTransactions: queue.transactions)
    }

    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        ko_purchaseCallback = callback
        let logKey = UUID().uuidString
        let goodsCode = data["goodsCode"] ?? ""

        guard SKPaymentQueue.canMakePayments() else {
            callback?("failed", "Apple Pay is not available")
            ko_iapTrace(logKey: logKey, event: "start create order", resultCode: -1, result: "Can not make payments", code: goodsCode, orderId: "")
            return
        }

        ko_iapTrace(logKey: logKey, event: "start create order", resultCode: 0, result: data, code: goodsCode, orderId: "")

        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            self.ko_processCreateOrderResult(result, logKey: logKey, callback: callback)
        }
    }

    fileprivate func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        let username = transaction.payment.applicationUsername
        let hasUsername = username.map { !$0.isEmpty } == true
        let resolved = hasUsername
            ? ko_repository.ko_getOrder(byOrderNo: username!)
            : ko_repository.ko_getLastOrder(byGoodsCode: transaction.payment.productIdentifier)

        return resolved.map { base in
            var order = base
            let existingKey = order["logUUid"] as? String
            if existingKey == nil || existingKey!.isEmpty {
                order["logUUid"] = UUID().uuidString
            }
            return order
        }
    }

    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        let goodsCode = transaction.payment.productIdentifier
        let orderNo = (order["orderNo"] as? String) ?? ""

        ko_executePurchasedPipeline(
            transaction: transaction,
            order: order,
            logKey: logKey,
            goodsCode: goodsCode,
            orderNo: orderNo
        )
    }

    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        let errorDesc = "fail: " + (transaction.error?.localizedDescription ?? "")

        ko_traceStep(logKey: logKey, fields: [
            "event": "payment result",
            "resultCode": -1,
            "result": errorDesc,
            "code": transaction.payment.productIdentifier,
            "orderId": (order["orderNo"] as? String) ?? ""
        ])

        SKPaymentQueue.default().finishTransaction(transaction)
        ko_removeOrderEntry(for: transaction, goodsCode: transaction.payment.productIdentifier)

        let isCancelled = (transaction.error as NSError?).map { $0.code == SKError.paymentCancelled.rawValue } == true
        isCancelled ? ko_purchaseCallback?("cancelled", nil) : ko_purchaseCallback?("failed", "Purchase Failure")
    }

    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        let handlers: [SKPaymentTransactionState: (SKPaymentTransaction) -> Void] = [
            .purchased: { [weak self] t in self?.ko_handlePurchased(t) },
            .failed:    { [weak self] t in self?.ko_handleFailed(t) }
        ]
        DispatchQueue.main.async {
            transactions.forEach { transaction in
                handlers[transaction.transactionState]?(transaction)
            }
        }
    }
}

// MARK: - 私有辅助（日志 / 参数 / 订单清理）

private extension KoIAPService {

    /// 通用门面：将字段字典写入日志步骤
    func ko_traceStep(logKey: String, fields: [String: Any]) {
        ko_repository.ko_logNextStep(key: logKey) { map in
            fields.forEach { map[$0.key] = $0.value }
        }
    }

    func ko_iapTrace(logKey: String, event: String, resultCode: Int, result: Any, code: String, orderId: String) {
        ko_traceStep(logKey: logKey, fields: [
            "event": event,
            "resultCode": resultCode,
            "result": result,
            "code": code,
            "orderId": orderId
        ])
    }

    /// 与旧版一致：仅写 event / resultCode / result / orderId，不写 `code`。
    func ko_iapTraceCreateOrderResult(logKey: String, resp: KoNetworkResponse, orderNo: String) {
        ko_traceStep(logKey: logKey, fields: [
            "event": "create order result",
            "resultCode": resp.ko_code,
            "result": resp.ko_toJson(),
            "orderId": orderNo
        ])
    }

    /// 与旧版一致：仅写三步字段。
    func ko_iapTraceStartQueryProduct(logKey: String) {
        ko_traceStep(logKey: logKey, fields: [
            "event": "start query product",
            "resultCode": 0,
            "result": ""
        ])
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
        let username = transaction.payment.applicationUsername
        let useOrderNo = username.map { !$0.isEmpty } == true
        if useOrderNo, let orderNo = username {
            ko_repository.ko_removeOrder(byOrderNo: orderNo)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: goodsCode)
        }
    }

    // MARK: ko_startPurchase 阶段分解

    func ko_processCreateOrderResult(_ result: [String: Any], logKey: String, callback: ((String, Any?) -> Void)?) {
        guard let resp = result["resp"] as? KoNetworkResponse else {
            callback?("failed", nil)
            return
        }
        let serverOrder = result["result"] as? [String: Any]
        ko_iapTraceCreateOrderResult(logKey: logKey, resp: resp, orderNo: (serverOrder?["orderNo"] as? String) ?? "")

        guard let order = serverOrder else {
            if let msg = result["msg"] as? String, !msg.isEmpty {
                callback?("failed", msg)
            } else {
                callback?("failed", nil)
            }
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

    // MARK: ko_handlePurchased 阶段 Pipeline

    func ko_executePurchasedPipeline(transaction: SKPaymentTransaction, order: [String: Any], logKey: String, goodsCode: String, orderNo: String) {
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
            self.ko_applyVerifyReceiptOutcome(result, transaction: transaction, order: order, logKey: logKey, goodsCode: goodsCode, orderNo: orderNo)
        }
    }

    func ko_applyVerifyReceiptOutcome(_ result: [String: Any], transaction: SKPaymentTransaction, order: [String: Any], logKey: String, goodsCode: String, orderNo: String) {
        guard let resp = result["resp"] as? KoNetworkResponse else {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
            return
        }
        let ok = (result["result"] as? Bool) == true
        ko_iapTrace(
            logKey: logKey,
            event: "verify receipt result",
            resultCode: ok ? 0 : resp.ko_code,
            result: resp.ko_toJson(),
            code: goodsCode,
            orderId: orderNo
        )

        guard ok else {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
            return
        }

        let paidAmount = (order["paidAmount"] as? Double) ?? 0
        let paidCurrency = (order["paidCurrency"] as? String) ?? ""
        ko_analyticsService.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_removeOrderEntry(for: transaction, goodsCode: goodsCode)
        ko_purchaseCallback?("success", order)
    }
}

extension KoIAPService: SKProductsRequestDelegate {
    public func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        let fallbackKey = UUID().uuidString

        guard let product = response.products.first else {
            ko_handleInvalidProductResponse(response, fallbackKey: fallbackKey)
            return
        }
        ko_handleValidProductResponse(product, fallbackKey: fallbackKey)
    }

    /// 处理商品查询失败分支
    private func ko_handleInvalidProductResponse(_ response: SKProductsResponse, fallbackKey: String) {
        ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
        let invalidId = response.invalidProductIdentifiers.first ?? ""
        let order = ko_repository.ko_getLastOrder(byGoodsCode: invalidId) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? fallbackKey
        ko_iapTrace(logKey: logKey, event: "query product result", resultCode: -1, result: "fail, products is empty", code: invalidId, orderId: (order["orderNo"] as? String) ?? "")
    }

    /// 处理商品查询成功分支
    private func ko_handleValidProductResponse(_ product: SKProduct, fallbackKey: String) {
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

extension KoIAPService: SKPaymentTransactionObserver {
    public func paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        ko_paymentQueue(queue, updatedTransactions: transactions)
    }
}

extension KoIAPService {

    func ko_createOrder(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_networkClient.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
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

    func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_networkClient.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            if respon.ko_code == 0, let ok = respon.ko_data as? Bool, ok {
                completion(["result": true, "code": 0, "resp": respon])
            } else {
                completion(["result": false, "msg": "Purchase Failure", "resp": respon])
            }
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
