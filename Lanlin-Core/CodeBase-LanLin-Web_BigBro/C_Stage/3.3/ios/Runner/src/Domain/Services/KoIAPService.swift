// lanlin内购类

import Foundation
import StoreKit

/// 购买流程阶段跟踪器
private class KoPurchaseTracker: NSObject {
    var ko_logId: String = ""
    var ko_goodsCode: String = ""
    var ko_orderNo: String = ""
    var ko_order: [String: Any] = [:]
    
    /// 通过交易信息填充
    func ko_fillFromTransaction(_ transaction: SKPaymentTransaction, repo: KoOrderRepository) {
        ko_goodsCode = transaction.payment.productIdentifier
        var foundOrder: [String: Any]?
        if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
            foundOrder = repo.ko_getOrder(byOrderNo: orderNo)
        } else {
            foundOrder = repo.ko_getLastOrder(byGoodsCode: ko_goodsCode)
        }
        if foundOrder != nil {
            ko_order = foundOrder!
        }
        ko_orderNo = (ko_order["orderNo"] as? String) ?? ""
        let existingLog = ko_order["logUUid"] as? String
        ko_logId = (existingLog != nil && !existingLog!.isEmpty) ? existingLog! : UUID().uuidString
    }
}

public class KoIAPService: NSObject, SKPaymentQueueDelegate  {
    
    var ko_purchaseCallback: ((String, Any?) -> Void)?
    
    fileprivate lazy var ko_repository: KoOrderRepository = {
        return KoDependencyContainer.default.ko_orderRepository
    }()
    
    fileprivate lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoDependencyContainer.default.ko_analyticsService
    }()
    
    /// 启动IAP服务
    /// 功能：占位方法，用于初始化IAP相关服务
    /// 重构检查重点：是否需要实际的初始化逻辑，方法命名的清晰性
    func ko_start() {
        SKPaymentQueue.default().add(self)
        paymentQueue(SKPaymentQueue.default(), updatedTransactions: SKPaymentQueue.default().transactions)
    }
    
    /// 启动购买流程
    /// 功能：检查支付能力，创建订单，获取商品信息，启动购买
    /// 重构检查重点：异步操作的错误处理，状态管理，回调的统一性
    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        self.ko_purchaseCallback = callback
        let logUUid = UUID().uuidString
        
        guard SKPaymentQueue.canMakePayments() else {
            callback?("failed", "Apple Pay is not available")
            ko_recordLog(logUUid, event: "start create order", code: -1, result: "Can not make payments", goodsCode: data["goodsCode"] ?? "", orderId: "")
            return
        }
        
        ko_recordLog(logUUid, event: "start create order", code: 0, result: data, goodsCode: data["goodsCode"] ?? "", orderId: "")
        
        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            self.ko_handleCreateOrderResult(result, logId: logUUid, callback: callback)
        }
    }
    
    fileprivate func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        let tracker = KoPurchaseTracker()
        tracker.ko_fillFromTransaction(transaction, repo: ko_repository)
        var order = tracker.ko_order
        if order.isEmpty { return nil }
        order["logUUid"] = tracker.ko_logId
        return order
    }
    
    private func ko_getLocalReceiptString() -> String? {
        guard let receiptUrl = Bundle.main.appStoreReceiptURL,
              let data = try? Data(contentsOf: receiptUrl) else {
            return nil
        }
        return data.base64EncodedString()
    }
    
    /// 处理购买成功的交易
    /// 功能：获取凭证、验证交易、完成交易、记录分析事件
    /// 重构检查重点：交易完成的时机，错误恢复机制，状态管理
    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let tracker = KoPurchaseTracker()
        tracker.ko_fillFromTransaction(transaction, repo: ko_repository)
        let order = tracker.ko_order
        let uuid = tracker.ko_logId
        let goodsCode = tracker.ko_goodsCode
        let orderNo = tracker.ko_orderNo
        
        var parameters: [String: String] = [:]
        parameters["orderNo"] = orderNo
        parameters["type"] = "1"
        parameters["transactionId"] = transaction.transactionIdentifier ?? ""
        parameters["payload"] = ""
        
        guard let payload = ko_getLocalReceiptString() else {
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            SKReceiptRefreshRequest().start()
            ko_recordLog(uuid, event: "payment result", code: -1, result: parameters, goodsCode: goodsCode, orderId: orderNo)
            return
        }
        
        parameters["payload"] = payload
        ko_recordLog(uuid, event: "payment result", code: 0, result: parameters, goodsCode: goodsCode, orderId: orderNo)
        ko_recordLog(uuid, event: "start verify receipt", code: 0, result: parameters, goodsCode: goodsCode, orderId: orderNo)
        
        ko_verifyReceipt(data: parameters) { [weak self] result in
            guard let self = self else { return }
            self.ko_handleVerifyResult(result, transaction: transaction, order: order, logId: uuid, goodsCode: goodsCode, orderNo: orderNo)
        }
    }
    
    /// 处理购买失败的交易
    /// 功能：完成交易、清理订单、根据错误类型返回相应状态
    /// 重构检查重点：错误类型分类，清理逻辑，用户反馈
    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        let tracker = KoPurchaseTracker()
        tracker.ko_fillFromTransaction(transaction, repo: ko_repository)
        
        let errorDesc = "fail: " + (transaction.error?.localizedDescription ?? "")
        ko_recordLog(tracker.ko_logId, event: "payment result", code: -1, result: errorDesc, goodsCode: tracker.ko_goodsCode, orderId: tracker.ko_orderNo)
        
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_cleanupOrder(transaction)
        
        let callbackResult = ko_classifyTransactionError(transaction.error)
        ko_purchaseCallback?(callbackResult.0, callbackResult.1)
    }
    
    /// 处理支付队列交易状态更新
    /// 功能：在主线程上处理交易状态变化，分发到相应的处理方法
    /// 重构检查重点：线程安全性，状态处理的完整性，错误处理
    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        let handlers: [SKPaymentTransactionState: (SKPaymentTransaction) -> Void] = [
            .purchased: { [weak self] t in self?.ko_handlePurchased(t) },
            .failed: { [weak self] t in self?.ko_handleFailed(t) }
        ]
        DispatchQueue.main.async {
            transactions.forEach { transaction in
                handlers[transaction.transactionState]?(transaction)
            }
        }
    }
    
    // MARK: - Refactored Helpers
    
    /// 统一日志记录
    private func ko_recordLog(_ logId: String, event: String, code: Any, result: Any, goodsCode: String, orderId: String) {
        ko_repository.ko_logNextStep(key: logId) { map in
            map["event"] = event
            map["resultCode"] = code
            map["result"] = result
            map["code"] = goodsCode
            map["orderId"] = orderId
        }
    }
    
    /// 处理创建订单结果并推进购买流程
    private func ko_handleCreateOrderResult(_ result: [String: Any], logId: String, callback: ((String, Any?) -> Void)?) {
        let resp = result["resp"] as! KoNetworkResponse
        let order = result["result"] as? [String: Any]
        let resolvedOrderId = (order?["orderNo"] as? String) ?? ""
        
        ko_repository.ko_logNextStep(key: logId) { map in
            map["event"] = "create order result"
            map["resultCode"] = resp.ko_code
            map["result"] = resp.ko_toJson()
            map["orderId"] = resolvedOrderId
        }
        
        if let order = order {
            ko_analyticsService.ko_ajCreateOrderEvent()
            var mOrder: [String: Any] = [:]
            mOrder.merge(order) { (_, new) in new }
            mOrder["logUUid"] = logId
            ko_repository.ko_addOrder(mOrder)
            
            ko_repository.ko_logNextStep(key: logId) { map in
                map["event"] = "start query product"
                map["resultCode"] = 0
                map["result"] = ""
            }
            
            let code = (order["goodsCode"] as? String) ?? ""
            let request = SKProductsRequest(productIdentifiers: [code])
            request.delegate = self
            request.start()
        } else {
            let msg = result["msg"] as? String
            let hasMsg = msg != nil && !msg!.isEmpty
            callback?(hasMsg ? "failed" : "failed", hasMsg ? msg : nil)
        }
    }
    
    /// 处理验证收据结果
    private func ko_handleVerifyResult(_ result: [String: Any], transaction: SKPaymentTransaction, order: [String: Any], logId: String, goodsCode: String, orderNo: String) {
        let resp = result["resp"] as! KoNetworkResponse
        let verified = (result["result"] as? Bool) == true
        
        let logCode: Any = verified ? 0 : (resp.ko_code ?? -1)
        ko_recordLog(logId, event: "verify receipt result", code: logCode, result: resp.ko_toJson(), goodsCode: goodsCode, orderId: orderNo)
        
        guard verified else {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
            return
        }
        
        let paidAmount = (order["paidAmount"] as? Double) ?? 0
        let paidCurrency = (order["paidCurrency"] as? String) ?? ""
        ko_analyticsService.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
        
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_cleanupOrder(transaction)
        ko_purchaseCallback?("success", order)
    }
    
    /// 清理交易关联的订单
    private func ko_cleanupOrder(_ transaction: SKPaymentTransaction) {
        if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
            ko_repository.ko_removeOrder(byOrderNo: orderNo)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: transaction.payment.productIdentifier)
        }
    }
    
    /// 根据交易错误分类回调状态
    private func ko_classifyTransactionError(_ error: Error?) -> (String, Any?) {
        guard let nsError = error as NSError? else {
            return ("failed", "Purchase Failure")
        }
        if nsError.code == SKError.paymentCancelled.rawValue {
            return ("cancelled", nil)
        }
        return ("failed", "Purchase Failure")
    }
}

extension KoIAPService: SKProductsRequestDelegate {
    public func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        let fallbackId = UUID().uuidString
        
        guard let product = response.products.first else {
            ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
            let invalidCode = response.invalidProductIdentifiers.first ?? ""
            let order = ko_repository.ko_getLastOrder(byGoodsCode: invalidCode) ?? [:]
            let logUUid = (order["logUUid"] as? String) ?? fallbackId
            ko_recordLog(logUUid, event: "query product result", code: -1, result: "fail, products is empty", goodsCode: invalidCode, orderId: (order["orderNo"] as? String) ?? "")
            return
        }
        
        let productId = product.productIdentifier
        let order = ko_repository.ko_getLastOrder(byGoodsCode: productId) ?? [:]
        let logUUid = (order["logUUid"] as? String) ?? fallbackId
        let orderId = (order["orderNo"] as? String) ?? ""
        
        ko_recordLog(logUUid, event: "query product result", code: 0, result: "success", goodsCode: productId, orderId: orderId)
        ko_recordLog(logUUid, event: "start payment", code: 0, result: "", goodsCode: productId, orderId: orderId)
        
        let payment = SKMutablePayment(product: product)
        if let latestOrder = ko_repository.ko_getLastOrder(byGoodsCode: productId) {
            payment.applicationUsername = (latestOrder["orderNo"] as? String) ?? ""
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
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            let parsed = KoIAPService.ko_parseCreateOrderResponse(respon)
            completion(parsed)
        }
    }
    
    /// 验证购买凭证
    /// 功能：向后端发送购买凭证进行验证，确认购买的有效性
    func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            let isVerified = (respon.ko_code == 0) && ((respon.ko_data as? Bool) == true)
            var output: [String: Any] = [:]
            output["resp"] = respon
            if isVerified {
                output["result"] = true
                output["code"] = 0
            } else {
                output["result"] = false
                output["msg"] = "Purchase Failure"
            }
            completion(output)
        }
    }
    
    /// 解析创建订单响应
    private static func ko_parseCreateOrderResponse(_ respon: KoNetworkResponse) -> [String: Any] {
        let requiredFields: [String] = ["orderNo", "goodsCode"]
        guard respon.ko_code == 0,
              let value = respon.ko_data as? [String: Any] else {
            var failResult: [String: Any] = [:]
            failResult["msg"] = respon.ko_msg.count > 0 ? respon.ko_msg : "Purchase Failure"
            failResult["resp"] = respon
            return failResult
        }
        let orderNo = value["orderNo"] as? String
        let goodsCode = value["goodsCode"] as? String
        let fieldsValid = requiredFields.allSatisfy { key in
            guard let val = value[key] as? String else { return false }
            return !val.isEmpty
        }
        guard fieldsValid, let paidAmount = value["paidAmount"] as? Double,
              let paidCurrency = value["paidCurrency"] as? String else {
            var failResult: [String: Any] = [:]
            failResult["msg"] = respon.ko_msg.count > 0 ? respon.ko_msg : "Purchase Failure"
            failResult["resp"] = respon
            return failResult
        }
        var order: [String: Any] = [:]
        order["orderNo"] = orderNo
        order["goodsCode"] = goodsCode
        order["paidAmount"] = paidAmount
        order["paidCurrency"] = paidCurrency
        var successResult: [String: Any] = [:]
        successResult["result"] = order
        successResult["resp"] = respon
        return successResult
    }
}
