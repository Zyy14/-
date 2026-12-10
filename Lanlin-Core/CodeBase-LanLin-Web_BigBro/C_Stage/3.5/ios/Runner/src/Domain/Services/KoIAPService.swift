// lanlin内购类

import Foundation
import StoreKit

public class KoIAPService: NSObject, SKPaymentQueueDelegate  {
    
    var ko_purchaseCallback: ((String, Any?) -> Void)?
    
    fileprivate lazy var ko_repository: KoOrderRepository = {
        return KoDependencyContainer.default.ko_orderRepository
    }()
    
    fileprivate lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoDependencyContainer.default.ko_analyticsService
    }()
    
    fileprivate var ko_transactionHandlers: [SKPaymentTransactionState: (SKPaymentTransaction) -> Void] {
        return [
            .purchased: { [weak self] tx in self?.ko_handlePurchased(tx) },
            .failed: { [weak self] tx in self?.ko_handleFailed(tx) }
        ]
    }
    
    /// 启动IAP服务
    /// 功能：占位方法，用于初始化IAP相关服务
    /// 重构检查重点：是否需要实际的初始化逻辑，方法命名的清晰性
    func ko_start() {
        
        let queue = SKPaymentQueue.default()
        ko_registerObserver(queue)
        ko_processPendingTransactions(queue)
    }
    
    fileprivate func ko_registerObserver(_ queue: SKPaymentQueue) {
        queue.add(self)
    }
    
    fileprivate func ko_processPendingTransactions(_ queue: SKPaymentQueue) {
        paymentQueue(queue, updatedTransactions: queue.transactions)
    }
    
    /// 启动购买流程
    /// 功能：检查支付能力，创建订单，获取商品信息，启动购买
    /// 重构检查重点：异步操作的错误处理，状态管理，回调的统一性
    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        
        self.ko_purchaseCallback = callback
        
        var context: [String: Any] = [:]
        context["logUUid"] = UUID().uuidString
        context["data"] = data
        context["callback"] = callback as Any
        
        let paymentAvailable = SKPaymentQueue.canMakePayments()
        
        guard paymentAvailable else {
            ko_handlePaymentUnavailable(context)
            return
        }
        
        ko_proceedWithPurchase(context)
    }
    
    fileprivate func ko_handlePaymentUnavailable(_ context: [String: Any]) {
        let callback = ko_purchaseCallback
        let logUUid = context["logUUid"] as? String ?? ""
        let data = context["data"] as? [String: String] ?? [:]
        
        callback?("failed", "Apple Pay is not available")
        
        ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "start create order"
            map["resultCode"] = -1
            map["result"] = "Can not make payments"
            map["code"] = data["goodsCode"] ?? ""
            map["orderId"] = ""
        }
    }
    
    fileprivate func ko_proceedWithPurchase(_ context: [String: Any]) {
        let logUUid = context["logUUid"] as? String ?? ""
        let data = context["data"] as? [String: String] ?? [:]
        
        ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "start create order"
            map["resultCode"] = 0
            map["result"] = data
            map["code"] = data["goodsCode"] ?? ""
            map["orderId"] = ""
        }
        
        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            self.ko_handleOrderCreationResult(result, logUUid: logUUid)
        }
    }
    
    fileprivate func ko_handleOrderCreationResult(_ result: [String: Any], logUUid: String) {
        let resp = result["resp"] as! KoNetworkResponse
        let orderData = result["result"] as? [String: Any]
        
        ko_logOrderCreationResult(resp, order: orderData, logUUid: logUUid)
        
        if let order = orderData {
            ko_processSuccessfulOrder(order, logUUid: logUUid)
        } else {
            ko_handleOrderCreationFailure(result)
        }
    }
    
    fileprivate func ko_logOrderCreationResult(_ resp: KoNetworkResponse, order: [String: Any]?, logUUid: String) {
        let orderNo = order.flatMap { $0["orderNo"] as? String } ?? ""
        ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "create order result"
            map["resultCode"] = resp.ko_code
            map["result"] = resp.ko_toJson()
            map["orderId"] = orderNo
        }
    }
    
    fileprivate func ko_processSuccessfulOrder(_ order: [String: Any], logUUid: String) {
        ko_analyticsService.ko_ajCreateOrderEvent()
        
        var mOrder: [String: Any] = [:]
        mOrder.merge(order) { (_, new) in new }
        mOrder["logUUid"] = logUUid
        ko_repository.ko_addOrder(mOrder)
        
        ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "start query product"
            map["resultCode"] = 0
            map["result"] = ""
        }
        
        let code = (order["goodsCode"] as? String) ?? ""
        ko_initiateProductRequest(code)
    }
    
    fileprivate func ko_initiateProductRequest(_ productCode: String) {
        let request = SKProductsRequest(productIdentifiers: [productCode])
        request.delegate = self
        request.start()
    }
    
    fileprivate func ko_handleOrderCreationFailure(_ result: [String: Any]) {
        let msg = result["msg"] as? String
        let hasMessage = msg != nil && !msg!.isEmpty
        ko_purchaseCallback?("failed", hasMessage ? msg : nil)
    }
    
    fileprivate func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        
        let payment = transaction.payment
        let orderNo = payment.applicationUsername
        let productId = payment.productIdentifier
        
        var order = ko_resolveOrder(orderNo: orderNo, productId: productId)
        order = ko_ensureLogUUid(order)
        return order
    }
    
    fileprivate func ko_resolveOrder(orderNo: String?, productId: String) -> [String: Any]? {
        let hasOrderNo = orderNo != nil && !orderNo!.isEmpty
        if hasOrderNo {
            return ko_repository.ko_getOrder(byOrderNo: orderNo!)
        }
        return ko_repository.ko_getLastOrder(byGoodsCode: productId)
    }
    
    fileprivate func ko_ensureLogUUid(_ order: [String: Any]?) -> [String: Any]? {
        guard var mutableOrder = order else { return nil }
        let existingUUid = mutableOrder["logUUid"] as? String
        let needsUUid = existingUUid == nil || existingUUid!.count == 0
        if needsUUid {
            mutableOrder["logUUid"] = UUID().uuidString
        }
        return mutableOrder
    }
    
    private func ko_getLocalReceiptString() -> String? {
        
        let receiptUrl = Bundle.main.appStoreReceiptURL
        let receiptData = receiptUrl.flatMap { try? Data(contentsOf: $0) }
        return receiptData.map { $0.base64EncodedString() }
    }
    
    /// 处理购买成功的交易
    /// 功能：获取凭证、验证交易、完成交易、记录分析事件
    /// 重构检查重点：交易完成的时机，错误恢复机制，状态管理
    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        
        var txContext: [String: Any] = [:]
        let order = ko_getOrder(transaction) ?? [:]
        txContext["order"] = order
        txContext["uuid"] = (order["logUUid"] as? String) ?? UUID().uuidString
        txContext["goodsCode"] = transaction.payment.productIdentifier
        txContext["orderNo"] = (order["orderNo"] as? String) ?? ""
        txContext["transaction"] = transaction
        
        var parameters = ko_buildPurchaseParameters(txContext)
        
        let payload = ko_getLocalReceiptString()
        let hasPayload = payload != nil
        
        guard hasPayload else {
            ko_handleMissingReceipt(txContext, parameters: parameters)
            return
        }
        
        parameters["payload"] = payload!
        txContext["parameters"] = parameters
        
        ko_proceedWithReceiptVerification(txContext)
    }
    
    fileprivate func ko_buildPurchaseParameters(_ context: [String: Any]) -> [String: String] {
        let orderNo = context["orderNo"] as? String ?? ""
        let transaction = context["transaction"] as? SKPaymentTransaction
        var params: [String: String] = [:]
        params["orderNo"] = orderNo
        params["type"] = "1"
        params["transactionId"] = transaction?.transactionIdentifier ?? ""
        params["payload"] = ""
        return params
    }
    
    fileprivate func ko_handleMissingReceipt(_ context: [String: Any], parameters: [String: String]) {
        let uuid = context["uuid"] as? String ?? ""
        let goodsCode = context["goodsCode"] as? String ?? ""
        let orderNo = context["orderNo"] as? String ?? ""
        
        ko_purchaseCallback?("failed", "The transaction voucher is empty")
        SKReceiptRefreshRequest().start()
        
        ko_repository.ko_logNextStep(key: uuid) { map in
            map["event"] = "payment result"
            map["resultCode"] = -1
            map["result"] = parameters
            map["code"] = goodsCode
            map["orderId"] = orderNo
        }
    }
    
    fileprivate func ko_proceedWithReceiptVerification(_ context: [String: Any]) {
        let uuid = context["uuid"] as? String ?? ""
        let goodsCode = context["goodsCode"] as? String ?? ""
        let orderNo = context["orderNo"] as? String ?? ""
        let parameters = context["parameters"] as? [String: String] ?? [:]
        let order = context["order"] as? [String: Any] ?? [:]
        let transaction = context["transaction"] as! SKPaymentTransaction
        
        ko_logPaymentResult(uuid: uuid, goodsCode: goodsCode, orderNo: orderNo, parameters: parameters, success: true)
        ko_logVerifyStart(uuid: uuid, goodsCode: goodsCode, orderNo: orderNo, parameters: parameters)
        
        ko_verifyReceipt(data: parameters) { [weak self] result in
            guard let self = self else { return }
            self.ko_handleVerificationResult(result, context: ["uuid": uuid, "goodsCode": goodsCode, "orderNo": orderNo, "order": order, "transaction": transaction])
        }
    }
    
    fileprivate func ko_logPaymentResult(uuid: String, goodsCode: String, orderNo: String, parameters: [String: String], success: Bool) {
        ko_repository.ko_logNextStep(key: uuid) { map in
            map["event"] = "payment result"
            map["resultCode"] = success ? 0 : -1
            map["result"] = parameters
            map["code"] = goodsCode
            map["orderId"] = orderNo
        }
    }
    
    fileprivate func ko_logVerifyStart(uuid: String, goodsCode: String, orderNo: String, parameters: [String: String]) {
        ko_repository.ko_logNextStep(key: uuid) { map in
            map["event"] = "start verify receipt"
            map["resultCode"] = 0
            map["result"] = parameters
            map["code"] = goodsCode
            map["orderId"] = orderNo
        }
    }
    
    fileprivate func ko_handleVerificationResult(_ result: [String: Any], context: [String: Any]) {
        let uuid = context["uuid"] as? String ?? ""
        let goodsCode = context["goodsCode"] as? String ?? ""
        let orderNo = context["orderNo"] as? String ?? ""
        let order = context["order"] as? [String: Any] ?? [:]
        let transaction = context["transaction"] as! SKPaymentTransaction
        
        let resp = result["resp"] as! KoNetworkResponse
        let verifySuccess = (result["result"] as? Bool) == true
        
        ko_logVerificationResult(uuid: uuid, goodsCode: goodsCode, orderNo: orderNo, resp: resp, success: verifySuccess)
        
        if verifySuccess {
            ko_completePurchaseSuccess(order: order, transaction: transaction, goodsCode: goodsCode)
        } else {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
        }
    }
    
    fileprivate func ko_logVerificationResult(uuid: String, goodsCode: String, orderNo: String, resp: KoNetworkResponse, success: Bool) {
        let resultCode = success ? 0 : (resp.ko_code ?? -1)
        ko_repository.ko_logNextStep(key: uuid) { map in
            map["event"] = "verify receipt result"
            map["resultCode"] = resultCode
            map["result"] = resp.ko_toJson()
            map["code"] = goodsCode
            map["orderId"] = orderNo
        }
    }
    
    fileprivate func ko_completePurchaseSuccess(order: [String: Any], transaction: SKPaymentTransaction, goodsCode: String) {
        let paidAmount = (order["paidAmount"] as? Double) ?? 0
        let paidCurrency = (order["paidCurrency"] as? String) ?? ""
        ko_analyticsService.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
        
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_cleanupOrder(transaction: transaction, goodsCode: goodsCode)
        ko_purchaseCallback?("success", order)
    }
    
    fileprivate func ko_cleanupOrder(transaction: SKPaymentTransaction, goodsCode: String) {
        let orderNo = transaction.payment.applicationUsername
        let hasOrderNo = orderNo != nil && !orderNo!.isEmpty
        if hasOrderNo {
            ko_repository.ko_removeOrder(byOrderNo: orderNo!)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: goodsCode)
        }
    }
    
    /// 处理购买失败的交易
    /// 功能：完成交易、清理订单、根据错误类型返回相应状态
    /// 重构检查重点：错误类型分类，清理逻辑，用户反馈
    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        
        let order = ko_getOrder(transaction) ?? [:]
        let logUUid = (order["logUUid"] as? String) ?? UUID().uuidString
        let goodsCode = transaction.payment.productIdentifier
        let orderNoFromOrder = (order["orderNo"] as? String) ?? ""
        
        let errorDesc = transaction.error?.localizedDescription ?? ""
        let resultMessage = "fail: " + errorDesc
        
        ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "payment result"
            map["resultCode"] = -1
            map["result"] = resultMessage
            map["code"] = goodsCode
            map["orderId"] = orderNoFromOrder
        }
        
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_cleanupOrder(transaction: transaction, goodsCode: goodsCode)
        
        ko_dispatchFailureCallback(transaction.error)
    }
    
    fileprivate func ko_dispatchFailureCallback(_ error: Error?) {
        let nsError = error as NSError?
        let isCancelled = nsError?.code == SKError.paymentCancelled.rawValue
        
        if isCancelled {
            ko_purchaseCallback?("cancelled", nil)
            return
        }
        ko_purchaseCallback?("failed", "Purchase Failure")
    }
    
    /// 处理支付队列交易状态更新
    /// 功能：在主线程上处理交易状态变化，分发到相应的处理方法
    /// 重构检查重点：线程安全性，状态处理的完整性，错误处理
    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        
        let handlers = ko_transactionHandlers
        DispatchQueue.main.async { [weak self] in
            guard self != nil else { return }
            transactions.forEach { transaction in
                let handler = handlers[transaction.transactionState]
                handler?(transaction)
            }
        }
    }
}

extension KoIAPService: SKProductsRequestDelegate {
    public func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        let uuid = UUID().uuidString
        guard let product = response.products.first else {
            ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
            
            let order = ko_repository.ko_getLastOrder(byGoodsCode: response.invalidProductIdentifiers.first ?? "") ?? [:]
            let logUUid = (order["logUUid"] as? String) ?? uuid
            self.ko_repository.ko_logNextStep(key: logUUid) { map in
                map["event"] = "query product result"
                map["resultCode"] = -1
                map["result"] = "fail, products is empty"
                map["code"] = response.invalidProductIdentifiers.first ?? ""
                map["orderId"] = (order["orderNo"] as? String) ?? ""
            }
            return
        }
        
        let order = ko_repository.ko_getLastOrder(byGoodsCode: product.productIdentifier) ?? [:]
        let logUUid = (order["logUUid"] as? String) ?? uuid
        self.ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "query product result"
            map["resultCode"] = 0
            map["result"] = "success"
            map["code"] = product.productIdentifier
            map["orderId"] = (order["orderNo"] as? String) ?? ""
        }
        
        self.ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "start payment"
            map["resultCode"] = 0
            map["result"] = ""
            map["code"] = product.productIdentifier
            map["orderId"] = (order["orderNo"] as? String) ?? ""
        }
        
        let payment = SKMutablePayment(product: product)
        if let order = ko_repository.ko_getLastOrder(byGoodsCode: product.productIdentifier) {
            payment.applicationUsername = (order["orderNo"] as? String) ?? ""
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
        
        let networkClient = KoDependencyContainer.default.ko_networkClient
        let url = KoApp.default.ko_createRecharge
        
        networkClient.ko_post(url: url, parameters: data) { respon in
            let parsed = self.ko_parseOrderResponse(respon)
            completion(parsed)
        }
    }
    
    fileprivate func ko_parseOrderResponse(_ respon: KoNetworkResponse) -> [String: Any] {
        let isSuccess = respon.ko_code == 0
        let value = respon.ko_data as? [String: Any]
        
        guard isSuccess, let data = value else {
            return ko_buildOrderFailureResult(respon)
        }
        
        let orderNo = data["orderNo"] as? String
        let goodsCode = data["goodsCode"] as? String
        let paidAmount = data["paidAmount"] as? Double
        let paidCurrency = data["paidCurrency"] as? String
        
        let hasRequiredFields = orderNo != nil && !orderNo!.isEmpty && goodsCode != nil && !goodsCode!.isEmpty && paidAmount != nil && paidCurrency != nil
        
        guard hasRequiredFields else {
            return ko_buildOrderFailureResult(respon)
        }
        
        var order: [String: Any] = [:]
        order["orderNo"] = orderNo!
        order["goodsCode"] = goodsCode!
        order["paidAmount"] = paidAmount!
        order["paidCurrency"] = paidCurrency!
        
        return ["result": order, "resp": respon]
    }
    
    fileprivate func ko_buildOrderFailureResult(_ respon: KoNetworkResponse) -> [String: Any] {
        let hasMessage = respon.ko_msg.count > 0
        let message = hasMessage ? respon.ko_msg : "Purchase Failure"
        return ["msg": message, "resp": respon]
    }
    
    /// 验证购买凭证
    /// 功能：向后端发送购买凭证进行验证，确认购买的有效性
    func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        
        let networkClient = KoDependencyContainer.default.ko_networkClient
        let url = KoApp.default.ko_paymentRecharge
        
        networkClient.ko_post(url: url, parameters: data) { respon in
            let parsed = self.ko_parseVerifyResponse(respon)
            completion(parsed)
        }
    }
    
    fileprivate func ko_parseVerifyResponse(_ respon: KoNetworkResponse) -> [String: Any] {
        let isSuccess = respon.ko_code == 0
        let dataValue = respon.ko_data as? Bool
        let verified = dataValue == true
        
        if isSuccess && verified {
            return ["result": true, "code": 0, "resp": respon]
        }
        return ["result": false, "msg": "Purchase Failure", "resp": respon]
    }
}
