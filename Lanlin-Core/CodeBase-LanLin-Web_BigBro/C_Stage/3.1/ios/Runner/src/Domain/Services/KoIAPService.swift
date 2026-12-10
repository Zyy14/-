// lanlin内购类

import Foundation
import StoreKit

/// 购买流程状态处理器
fileprivate class KoPurchaseFlowHandler {
    let ko_logId: String
    var ko_orderData: [String: Any]
    
    init(logId: String) {
        self.ko_logId = logId
        self.ko_orderData = [:]
    }
    
    /// 构建日志参数
    func ko_buildLogParams(event: String, code: Int, result: Any, goodsCode: String, orderId: String) -> [String: Any] {
        var params: [String: Any] = [:]
        params["event"] = event
        params["resultCode"] = code
        params["result"] = result
        params["code"] = goodsCode
        params["orderId"] = orderId
        return params
    }
}

/// 交易数据包装器
fileprivate class KoTransactionWrapper {
    let ko_transaction: SKPaymentTransaction
    let ko_orderInfo: [String: Any]
    let ko_trackingId: String
    
    init(transaction: SKPaymentTransaction, order: [String: Any], trackId: String) {
        self.ko_transaction = transaction
        self.ko_orderInfo = order
        self.ko_trackingId = trackId
    }
    
    /// 提取商品标识
    func ko_extractProductId() -> String {
        return ko_transaction.payment.productIdentifier
    }
    
    /// 提取订单号
    func ko_extractOrderNo() -> String {
        return (ko_orderInfo["orderNo"] as? String) ?? ""
    }
}

/// 凭证验证数据构建器
fileprivate class KoReceiptDataBuilder {
    private var ko_dataMap: [String: String] = [:]
    
    /// 设置订单号
    func ko_withOrderNo(_ orderNo: String) -> KoReceiptDataBuilder {
        ko_dataMap["orderNo"] = orderNo
        return self
    }
    
    /// 设置类型
    func ko_withType(_ type: String) -> KoReceiptDataBuilder {
        ko_dataMap["type"] = type
        return self
    }
    
    /// 设置交易ID
    func ko_withTransactionId(_ transactionId: String) -> KoReceiptDataBuilder {
        ko_dataMap["transactionId"] = transactionId
        return self
    }
    
    /// 设置凭证内容
    func ko_withPayload(_ payload: String) -> KoReceiptDataBuilder {
        ko_dataMap["payload"] = payload
        return self
    }
    
    /// 构建最终数据
    func ko_build() -> [String: String] {
        return ko_dataMap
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
        /* 原实现保留：
        SKPaymentQueue.default().add(self)
        paymentQueue(SKPaymentQueue.default(), updatedTransactions: SKPaymentQueue.default().transactions)
        */
        let queue = SKPaymentQueue.default()
        queue.add(self)
        let pendingTransactions = queue.transactions
        ko_processQueueTransactions(queue, transactions: pendingTransactions)
    }
    
    /// 处理队列中的交易
    private func ko_processQueueTransactions(_ queue: SKPaymentQueue, transactions: [SKPaymentTransaction]) {
        ko_paymentQueue(queue, updatedTransactions: transactions)
    }
    
    /// 启动购买流程
    /// 功能：检查支付能力，创建订单，获取商品信息，启动购买
    /// 重构检查重点：异步操作的错误处理，状态管理，回调的统一性
    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        /* 原实现保留：
        self.ko_purchaseCallback = callback
        let logUUid = UUID().uuidString
        guard SKPaymentQueue.canMakePayments() else {
            callback?("failed", "Apple Pay is not available")
            ko_repository.ko_logNextStep(key: logUUid) { map in
                map["event"] = "start create order"
                map["resultCode"] = -1
                map["result"] = "Can not make payments"
                map["code"] = data["goodsCode"] ?? ""
                map["orderId"] = ""
            }
            return
        }
        ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "start create order"
            map["resultCode"] = 0
            map["result"] = data
            map["code"] = data["goodsCode"] ?? ""
            map["orderId"] = ""
        }
        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            let resp = result["resp"] as! KoNetworkResponse
            if let order = result["result"] as? [String: Any] {
                self.ko_repository.ko_logNextStep(key: logUUid) { map in
                    map["event"] = "create order result"
                    map["resultCode"] = resp.ko_code
                    map["result"] = resp.ko_toJson()
                    map["orderId"] = (order["orderNo"] as? String) ?? ""
                }
            } else {
                self.ko_repository.ko_logNextStep(key: logUUid) { map in
                    map["event"] = "create order result"
                    map["resultCode"] = resp.ko_code
                    map["result"] = resp.ko_toJson()
                    map["orderId"] = ""
                }
            }
            if let order = result["result"] as? [String: Any] {
                ko_analyticsService.ko_ajCreateOrderEvent()
                var mOrder: [String: Any] = [:]
                mOrder.merge(order) { (_, new) in new }
                mOrder["logUUid"] = logUUid
                self.ko_repository.ko_addOrder(mOrder)
                self.ko_repository.ko_logNextStep(key: logUUid) { map in
                    map["event"] = "start query product"
                    map["resultCode"] = 0
                    map["result"] = ""
                }
                let code = (order["goodsCode"] as? String) ?? ""
                let request = SKProductsRequest(productIdentifiers: [code])
                request.delegate = self
                request.start()
            } else if let msg = result["msg"] as? String, !msg.isEmpty {
                callback?("failed", msg)
            } else {
                callback?("failed", nil)
            }
        }
        */
        
        ko_purchaseCallback = callback
        let flowHandler = KoPurchaseFlowHandler(logId: UUID().uuidString)
        
        guard SKPaymentQueue.canMakePayments() else {
            callback?("failed", "Apple Pay is not available")
            ko_recordPaymentUnavailableLog(flowHandler: flowHandler, purchaseData: data)
            return
        }
        
        ko_recordPaymentAvailableLog(flowHandler: flowHandler, purchaseData: data)
        ko_executeOrderCreation(flowHandler: flowHandler, purchaseData: data, callback: callback)
    }
    
    /// 记录支付不可用日志
    private func ko_recordPaymentUnavailableLog(flowHandler: KoPurchaseFlowHandler, purchaseData: [String: String]) {
        let logParams = flowHandler.ko_buildLogParams(
            event: "start create order",
            code: -1,
            result: "Can not make payments",
            goodsCode: purchaseData["goodsCode"] ?? "",
            orderId: ""
        )
        ko_repository.ko_logNextStep(key: flowHandler.ko_logId) { map in
            logParams.forEach { map[$0.key] = $0.value }
        }
    }
    
    /// 记录支付可用日志
    private func ko_recordPaymentAvailableLog(flowHandler: KoPurchaseFlowHandler, purchaseData: [String: String]) {
        let logParams = flowHandler.ko_buildLogParams(
            event: "start create order",
            code: 0,
            result: purchaseData,
            goodsCode: purchaseData["goodsCode"] ?? "",
            orderId: ""
        )
        ko_repository.ko_logNextStep(key: flowHandler.ko_logId) { map in
            logParams.forEach { map[$0.key] = $0.value }
        }
    }
    
    /// 执行订单创建流程
    private func ko_executeOrderCreation(flowHandler: KoPurchaseFlowHandler, purchaseData: [String: String], callback: ((String, Any?) -> Void)?) {
        ko_createOrder(data: purchaseData) { [weak self] result in
            guard let self = self else { return }
            self.ko_processOrderCreationResult(flowHandler: flowHandler, result: result, callback: callback)
        }
    }
    
    /// 处理订单创建结果
    private func ko_processOrderCreationResult(flowHandler: KoPurchaseFlowHandler, result: [String: Any], callback: ((String, Any?) -> Void)?) {
        let response = result["resp"] as! KoNetworkResponse
        
        ko_recordOrderCreationLog(flowHandler: flowHandler, response: response, result: result)
        
        if let orderData = result["result"] as? [String: Any] {
            ko_proceedWithOrder(flowHandler: flowHandler, orderData: orderData)
        } else {
            ko_handleOrderCreationFailure(result: result, callback: callback)
        }
    }
    
    /// 记录订单创建日志
    private func ko_recordOrderCreationLog(flowHandler: KoPurchaseFlowHandler, response: KoNetworkResponse, result: [String: Any]) {
        if let orderInfo = result["result"] as? [String: Any] {
            let orderId = (orderInfo["orderNo"] as? String) ?? ""
            ko_repository.ko_logNextStep(key: flowHandler.ko_logId) { map in
                map["event"] = "create order result"
                map["resultCode"] = response.ko_code
                map["result"] = response.ko_toJson()
                map["orderId"] = orderId
            }
        } else {
            ko_repository.ko_logNextStep(key: flowHandler.ko_logId) { map in
                map["event"] = "create order result"
                map["resultCode"] = response.ko_code
                map["result"] = response.ko_toJson()
                map["orderId"] = ""
            }
        }
    }
    
    /// 继续处理订单
    private func ko_proceedWithOrder(flowHandler: KoPurchaseFlowHandler, orderData: [String: Any]) {
        ko_analyticsService.ko_ajCreateOrderEvent()
        
        var enrichedOrder: [String: Any] = [:]
        enrichedOrder.merge(orderData) { (_, new) in new }
        enrichedOrder["logUUid"] = flowHandler.ko_logId
        
        ko_repository.ko_addOrder(enrichedOrder)
        
        ko_initiateProductQuery(flowHandler: flowHandler, orderData: orderData)
    }
    
    /// 启动商品查询
    private func ko_initiateProductQuery(flowHandler: KoPurchaseFlowHandler, orderData: [String: Any]) {
        ko_repository.ko_logNextStep(key: flowHandler.ko_logId) { map in
            map["event"] = "start query product"
            map["resultCode"] = 0
            map["result"] = ""
        }
        
        let productCode = (orderData["goodsCode"] as? String) ?? ""
        let productRequest = SKProductsRequest(productIdentifiers: [productCode])
        productRequest.delegate = self
        productRequest.start()
    }
    
    /// 处理订单创建失败
    private func ko_handleOrderCreationFailure(result: [String: Any], callback: ((String, Any?) -> Void)?) {
        if let errorMessage = result["msg"] as? String, errorMessage.isEmpty == false {
            callback?("failed", errorMessage)
        } else {
            callback?("failed", nil)
        }
    }
    
    fileprivate func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        /* 原实现保留：
        var order: [String: Any]?
        if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
            order = ko_repository.ko_getOrder(byOrderNo: orderNo)
        } else {
            order = ko_repository.ko_getLastOrder(byGoodsCode: transaction.payment.productIdentifier)
        }
        if order != nil, (order!["logUUid"] as? String) == nil || ((order!["logUUid"] as? String)!).count == 0 {
            order!["logUUid"] = UUID().uuidString
        }
        return order
        */
        
        let orderInfo = ko_fetchOrderByStrategy(transaction: transaction)
        let finalOrder = ko_ensureOrderTrackingId(orderInfo: orderInfo)
        return finalOrder
    }
    
    /// 按策略获取订单
    private func ko_fetchOrderByStrategy(transaction: SKPaymentTransaction) -> [String: Any]? {
        let username = transaction.payment.applicationUsername
        let shouldUseOrderNo = (username != nil) && (username!.isEmpty == false)
        
        if shouldUseOrderNo {
            return ko_repository.ko_getOrder(byOrderNo: username!)
        } else {
            let productId = transaction.payment.productIdentifier
            return ko_repository.ko_getLastOrder(byGoodsCode: productId)
        }
    }
    
    /// 确保订单有追踪ID
    private func ko_ensureOrderTrackingId(orderInfo: [String: Any]?) -> [String: Any]? {
        guard var validOrder = orderInfo else {
            return nil
        }
        
        let existingTrackId = validOrder["logUUid"] as? String
        let needsTrackId = (existingTrackId == nil) || (existingTrackId!.count == 0)
        
        if needsTrackId {
            validOrder["logUUid"] = UUID().uuidString
        }
        
        return validOrder
    }
    
    private func ko_getLocalReceiptString() -> String? {
        /* 原实现保留：
        guard let receiptUrl = Bundle.main.appStoreReceiptURL,
              let data = try? Data(contentsOf: receiptUrl) else {
            return nil
        }
        return data.base64EncodedString()
        */
        
        let receiptLocation = Bundle.main.appStoreReceiptURL
        guard let validUrl = receiptLocation else {
            return nil
        }
        
        let receiptData = try? Data(contentsOf: validUrl)
        guard let validData = receiptData else {
            return nil
        }
        
        return validData.base64EncodedString()
    }
    
    /// 处理购买成功的交易
    /// 功能：获取凭证、验证交易、完成交易、记录分析事件
    /// 重构检查重点：交易完成的时机，错误恢复机制，状态管理
    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        /* 原实现保留：
        let order = ko_getOrder(transaction) ?? [:]
        let uuid = (order["logUUid"] as? String) ?? UUID().uuidString
        let goodsCode = transaction.payment.productIdentifier
        let orderNo = (order["orderNo"] as? String) ?? ""
        var parameters: [String: String] = [:]
        parameters["orderNo"] = orderNo
        parameters["type"] = "1"
        parameters["transactionId"] = transaction.transactionIdentifier ?? ""
        parameters["payload"] = ""
        guard let payload = ko_getLocalReceiptString() else {
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            SKReceiptRefreshRequest().start()
            ko_repository.ko_logNextStep(key: uuid) { map in
                map["event"] = "payment result"
                map["resultCode"] = -1
                map["result"] = parameters
                map["code"] = goodsCode
                map["orderId"] = orderNo
            }
            return
        }
        parameters["payload"] = payload
        ko_repository.ko_logNextStep(key: uuid) { map in
            map["event"] = "payment result"
            map["resultCode"] = 0
            map["result"] = parameters
            map["code"] = goodsCode
            map["orderId"] = orderNo
        }
        ko_repository.ko_logNextStep(key: uuid) { map in
            map["event"] = "start verify receipt"
            map["resultCode"] = 0
            map["result"] = parameters
            map["code"] = goodsCode
            map["orderId"] = orderNo
        }
        ko_verifyReceipt(data: parameters) { [weak self] result in
            guard let self = self else { return }
            let resp = result["resp"] as! KoNetworkResponse
            if let r = result["result"] as? Bool, r == true {
                self.ko_repository.ko_logNextStep(key: uuid) { map in
                    map["event"] = "verify receipt result"
                    map["resultCode"] = 0
                    map["result"] = resp.ko_toJson()
                    map["code"] = goodsCode
                    map["orderId"] = orderNo
                }
            } else {
                self.ko_repository.ko_logNextStep(key: uuid) { map in
                    map["event"] = "verify receipt result"
                    map["resultCode"] = resp.ko_code ?? -1
                    map["result"] = resp.ko_toJson()
                    map["code"] = goodsCode
                    map["orderId"] = orderNo
                }
            }
            if let r = result["result"] as? Bool, r == true {
                let paidAmount = (order["paidAmount"] as? Double) ?? 0
                let paidCurrency = (order["paidCurrency"] as? String) ?? ""
                ko_analyticsService.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
                SKPaymentQueue.default().finishTransaction(transaction)
                if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
                    self.ko_repository.ko_removeOrder(byOrderNo: orderNo)
                } else {
                    self.ko_repository.ko_removeOrder(byGoodsCode: goodsCode)
                }
                self.ko_purchaseCallback?("success", order)
            } else {
                self.ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
            }
        }
        */
        
        let orderDetails = ko_getOrder(transaction) ?? [:]
        let wrapper = KoTransactionWrapper(
            transaction: transaction,
            order: orderDetails,
            trackId: (orderDetails["logUUid"] as? String) ?? UUID().uuidString
        )
        
        let receiptBuilder = ko_prepareReceiptData(wrapper: wrapper)
        
        guard let receiptContent = ko_getLocalReceiptString() else {
            ko_handleReceiptMissing(wrapper: wrapper, builder: receiptBuilder)
            return
        }
        
        let finalReceiptData = receiptBuilder.ko_withPayload(receiptContent).ko_build()
        
        ko_logPaymentSuccess(wrapper: wrapper, receiptData: finalReceiptData)
        ko_executeReceiptVerification(wrapper: wrapper, receiptData: finalReceiptData)
    }
    
    /// 准备凭证数据
    private func ko_prepareReceiptData(wrapper: KoTransactionWrapper) -> KoReceiptDataBuilder {
        let builder = KoReceiptDataBuilder()
        builder.ko_withOrderNo(wrapper.ko_extractOrderNo())
            .ko_withType("1")
            .ko_withTransactionId(wrapper.ko_transaction.transactionIdentifier ?? "")
            .ko_withPayload("")
        return builder
    }
    
    /// 处理凭证缺失
    private func ko_handleReceiptMissing(wrapper: KoTransactionWrapper, builder: KoReceiptDataBuilder) {
        ko_purchaseCallback?("failed", "The transaction voucher is empty")
        SKReceiptRefreshRequest().start()
        
        let partialData = builder.ko_build()
        ko_repository.ko_logNextStep(key: wrapper.ko_trackingId) { map in
            map["event"] = "payment result"
            map["resultCode"] = -1
            map["result"] = partialData
            map["code"] = wrapper.ko_extractProductId()
            map["orderId"] = wrapper.ko_extractOrderNo()
        }
    }
    
    /// 记录支付成功日志
    private func ko_logPaymentSuccess(wrapper: KoTransactionWrapper, receiptData: [String: String]) {
        ko_repository.ko_logNextStep(key: wrapper.ko_trackingId) { map in
            map["event"] = "payment result"
            map["resultCode"] = 0
            map["result"] = receiptData
            map["code"] = wrapper.ko_extractProductId()
            map["orderId"] = wrapper.ko_extractOrderNo()
        }
        
        ko_repository.ko_logNextStep(key: wrapper.ko_trackingId) { map in
            map["event"] = "start verify receipt"
            map["resultCode"] = 0
            map["result"] = receiptData
            map["code"] = wrapper.ko_extractProductId()
            map["orderId"] = wrapper.ko_extractOrderNo()
        }
    }
    
    /// 执行凭证验证
    private func ko_executeReceiptVerification(wrapper: KoTransactionWrapper, receiptData: [String: String]) {
        ko_verifyReceipt(data: receiptData) { [weak self] result in
            guard let self = self else { return }
            self.ko_processVerificationResult(wrapper: wrapper, result: result)
        }
    }
    
    /// 处理验证结果
    private func ko_processVerificationResult(wrapper: KoTransactionWrapper, result: [String: Any]) {
        let response = result["resp"] as! KoNetworkResponse
        let isVerified = (result["result"] as? Bool) == true
        
        ko_logVerificationResult(wrapper: wrapper, response: response, isVerified: isVerified)
        
        if isVerified {
            ko_finalizeSuccessfulPurchase(wrapper: wrapper)
        } else {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
        }
    }
    
    /// 记录验证结果日志
    private func ko_logVerificationResult(wrapper: KoTransactionWrapper, response: KoNetworkResponse, isVerified: Bool) {
        let resultCode = isVerified ? 0 : (response.ko_code ?? -1)
        ko_repository.ko_logNextStep(key: wrapper.ko_trackingId) { map in
            map["event"] = "verify receipt result"
            map["resultCode"] = resultCode
            map["result"] = response.ko_toJson()
            map["code"] = wrapper.ko_extractProductId()
            map["orderId"] = wrapper.ko_extractOrderNo()
        }
    }
    
    /// 完成成功的购买
    private func ko_finalizeSuccessfulPurchase(wrapper: KoTransactionWrapper) {
        let amount = (wrapper.ko_orderInfo["paidAmount"] as? Double) ?? 0
        let currency = (wrapper.ko_orderInfo["paidCurrency"] as? String) ?? ""
        ko_analyticsService.ko_trackPurchase(amount: amount, currency: currency)
        
        SKPaymentQueue.default().finishTransaction(wrapper.ko_transaction)
        
        ko_cleanupOrder(wrapper: wrapper)
        
        ko_purchaseCallback?("success", wrapper.ko_orderInfo)
    }
    
    /// 清理订单
    private func ko_cleanupOrder(wrapper: KoTransactionWrapper) {
        let username = wrapper.ko_transaction.payment.applicationUsername
        let hasOrderNo = (username != nil) && (username!.isEmpty == false)
        
        if hasOrderNo {
            ko_repository.ko_removeOrder(byOrderNo: username!)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: wrapper.ko_extractProductId())
        }
    }
    
    /// 处理购买失败的交易
    /// 功能：完成交易、清理订单、根据错误类型返回相应状态
    /// 重构检查重点：错误类型分类，清理逻辑，用户反馈
    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        /* 原实现保留：
        let order = ko_getOrder(transaction) ?? [:]
        let logUUid = (order["logUUid"] as? String) ?? UUID().uuidString
        self.ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "payment result"
            map["resultCode"] = -1
            map["result"] = "fail: " + (transaction.error?.localizedDescription ?? "")
            map["code"] = transaction.payment.productIdentifier
            map["orderId"] = (order["orderNo"] as? String) ?? ""
        }
        SKPaymentQueue.default().finishTransaction(transaction)
        if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
            ko_repository.ko_removeOrder(byOrderNo: orderNo)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: transaction.payment.productIdentifier)
        }
        if let error = transaction.error as NSError? {
            if error.code == SKError.paymentCancelled.rawValue {
                ko_purchaseCallback?("cancelled", nil)
            } else {
                ko_purchaseCallback?("failed", "Purchase Failure")
            }
        } else {
            ko_purchaseCallback?("failed", "Purchase Failure")
        }
        */
        
        let orderDetails = ko_getOrder(transaction) ?? [:]
        let trackingId = (orderDetails["logUUid"] as? String) ?? UUID().uuidString
        
        ko_recordFailureLog(transaction: transaction, trackingId: trackingId, orderDetails: orderDetails)
        
        SKPaymentQueue.default().finishTransaction(transaction)
        
        ko_removeFailedOrder(transaction: transaction)
        
        ko_notifyFailureResult(transaction: transaction)
    }
    
    /// 记录失败日志
    private func ko_recordFailureLog(transaction: SKPaymentTransaction, trackingId: String, orderDetails: [String: Any]) {
        let errorDescription = transaction.error?.localizedDescription ?? ""
        let failureMessage = "fail: " + errorDescription
        
        ko_repository.ko_logNextStep(key: trackingId) { map in
            map["event"] = "payment result"
            map["resultCode"] = -1
            map["result"] = failureMessage
            map["code"] = transaction.payment.productIdentifier
            map["orderId"] = (orderDetails["orderNo"] as? String) ?? ""
        }
    }
    
    /// 移除失败订单
    private func ko_removeFailedOrder(transaction: SKPaymentTransaction) {
        let orderIdentifier = transaction.payment.applicationUsername
        let useOrderNo = (orderIdentifier != nil) && (orderIdentifier!.isEmpty == false)
        
        if useOrderNo {
            ko_repository.ko_removeOrder(byOrderNo: orderIdentifier!)
        } else {
            let productId = transaction.payment.productIdentifier
            ko_repository.ko_removeOrder(byGoodsCode: productId)
        }
    }
    
    /// 通知失败结果
    private func ko_notifyFailureResult(transaction: SKPaymentTransaction) {
        guard let errorInfo = transaction.error as NSError? else {
            ko_purchaseCallback?("failed", "Purchase Failure")
            return
        }
        
        let cancelCode = SKError.paymentCancelled.rawValue
        if errorInfo.code == cancelCode {
            ko_purchaseCallback?("cancelled", nil)
        } else {
            ko_purchaseCallback?("failed", "Purchase Failure")
        }
    }
    
    /// 处理支付队列交易状态更新
    /// 功能：在主线程上处理交易状态变化，分发到相应的处理方法
    /// 重构检查重点：线程安全性，状态处理的完整性，错误处理
    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        /* 原实现保留：
        DispatchQueue.main.async {
            transactions.forEach { transaction in
                switch transaction.transactionState {
                case .purchased:
                    self.ko_handlePurchased(transaction)
                case .failed:
                    self.ko_handleFailed(transaction)
                default: break
                }
            }
        }
        */
        
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            self.ko_dispatchTransactions(transactions)
        }
    }
    
    /// 分发交易处理
    private func ko_dispatchTransactions(_ transactions: [SKPaymentTransaction]) {
        for item in transactions {
            ko_routeTransactionByState(item)
        }
    }
    
    /// 根据状态路由交易
    private func ko_routeTransactionByState(_ transaction: SKPaymentTransaction) {
        let state = transaction.transactionState
        
        if state == .purchased {
            ko_handlePurchased(transaction)
        } else if state == .failed {
            ko_handleFailed(transaction)
        }
    }
}

extension KoIAPService: SKProductsRequestDelegate {
    public func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        /* 原实现保留：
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
        */
        
        let fallbackId = UUID().uuidString
        let availableProducts = response.products
        
        guard let foundProduct = availableProducts.first else {
            ko_handleProductNotFound(response: response, fallbackId: fallbackId)
            return
        }
        
        ko_proceedWithProduct(product: foundProduct, fallbackId: fallbackId)
    }
    
    /// 处理商品未找到
    private func ko_handleProductNotFound(response: SKProductsResponse, fallbackId: String) {
        ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
        
        let invalidCode = response.invalidProductIdentifiers.first ?? ""
        let orderInfo = ko_repository.ko_getLastOrder(byGoodsCode: invalidCode) ?? [:]
        let trackId = (orderInfo["logUUid"] as? String) ?? fallbackId
        
        ko_repository.ko_logNextStep(key: trackId) { map in
            map["event"] = "query product result"
            map["resultCode"] = -1
            map["result"] = "fail, products is empty"
            map["code"] = invalidCode
            map["orderId"] = (orderInfo["orderNo"] as? String) ?? ""
        }
    }
    
    /// 继续处理找到的商品
    private func ko_proceedWithProduct(product: SKProduct, fallbackId: String) {
        let orderInfo = ko_repository.ko_getLastOrder(byGoodsCode: product.productIdentifier) ?? [:]
        let trackId = (orderInfo["logUUid"] as? String) ?? fallbackId
        
        ko_logProductQuerySuccess(productId: product.productIdentifier, trackId: trackId, orderInfo: orderInfo)
        ko_initiatePayment(product: product, trackId: trackId, orderInfo: orderInfo)
    }
    
    /// 记录商品查询成功
    private func ko_logProductQuerySuccess(productId: String, trackId: String, orderInfo: [String: Any]) {
        ko_repository.ko_logNextStep(key: trackId) { map in
            map["event"] = "query product result"
            map["resultCode"] = 0
            map["result"] = "success"
            map["code"] = productId
            map["orderId"] = (orderInfo["orderNo"] as? String) ?? ""
        }
        
        ko_repository.ko_logNextStep(key: trackId) { map in
            map["event"] = "start payment"
            map["resultCode"] = 0
            map["result"] = ""
            map["code"] = productId
            map["orderId"] = (orderInfo["orderNo"] as? String) ?? ""
        }
    }
    
    /// 启动支付
    private func ko_initiatePayment(product: SKProduct, trackId: String, orderInfo: [String: Any]) {
        let paymentRequest = SKMutablePayment(product: product)
        
        let freshOrderInfo = ko_repository.ko_getLastOrder(byGoodsCode: product.productIdentifier)
        if let validOrder = freshOrderInfo {
            let orderNumber = (validOrder["orderNo"] as? String) ?? ""
            paymentRequest.applicationUsername = orderNumber
        }
        
        SKPaymentQueue.default().add(paymentRequest)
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
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            if respon.ko_code == 0, let value = respon.ko_data as? [String: Any],
               let orderNo = value["orderNo"] as? String,
               let goodsCode = value["goodsCode"] as? String,
               let paidAmount = value["paidAmount"] as? Double,
               let paidCurrency = value["paidCurrency"] as? String,
               !orderNo.isEmpty, !goodsCode.isEmpty {
                var order: [String: Any] = [:]
                order["orderNo"] = orderNo
                order["goodsCode"] = goodsCode
                order["paidAmount"] = paidAmount
                order["paidCurrency"] = paidCurrency
                completion(["result": order, "resp" : respon])
            } else {
                completion(["msg": respon.ko_msg.count > 0 ? respon.ko_msg : "Purchase Failure", "resp" : respon])
            }
        }
        */
        
        let endpoint = KoApp.default.ko_createRecharge
        let client = KoDependencyContainer.default.ko_networkClient
        
        client.ko_post(url: endpoint, parameters: data) { response in
            let processedResult = self.ko_parseOrderResponse(response: response)
            completion(processedResult)
        }
    }
    
    /// 解析订单响应
    private func ko_parseOrderResponse(response: KoNetworkResponse) -> [String: Any] {
        let isSuccess = response.ko_code == 0
        guard isSuccess else {
            return ko_buildErrorResult(response: response)
        }
        
        guard let responseData = response.ko_data as? [String: Any] else {
            return ko_buildErrorResult(response: response)
        }
        
        let orderInfo = ko_extractOrderInfo(from: responseData)
        if let validOrder = orderInfo {
            return ["result": validOrder, "resp": response]
        } else {
            return ko_buildErrorResult(response: response)
        }
    }
    
    /// 提取订单信息
    private func ko_extractOrderInfo(from data: [String: Any]) -> [String: Any]? {
        guard let orderNo = data["orderNo"] as? String,
              let goodsCode = data["goodsCode"] as? String,
              let paidAmount = data["paidAmount"] as? Double,
              let paidCurrency = data["paidCurrency"] as? String else {
            return nil
        }
        
        let isOrderNoValid = orderNo.isEmpty == false
        let isGoodsCodeValid = goodsCode.isEmpty == false
        
        if isOrderNoValid && isGoodsCodeValid {
            var orderMap: [String: Any] = [:]
            orderMap["orderNo"] = orderNo
            orderMap["goodsCode"] = goodsCode
            orderMap["paidAmount"] = paidAmount
            orderMap["paidCurrency"] = paidCurrency
            return orderMap
        }
        
        return nil
    }
    
    /// 构建错误结果
    private func ko_buildErrorResult(response: KoNetworkResponse) -> [String: Any] {
        let hasMessage = response.ko_msg.count > 0
        let errorMessage = hasMessage ? response.ko_msg : "Purchase Failure"
        return ["msg": errorMessage, "resp": response]
    }
    
    /// 验证购买凭证
    /// 功能：向后端发送购买凭证进行验证，确认购买的有效性
    func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        /* 原实现保留：
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            if respon.ko_code == 0, let d = respon.ko_data as? Bool, d == true {
                completion(["result": true, "code" : 0, "resp" : respon])
            } else {
                completion(["result": false, "msg": "Purchase Failure", "resp" : respon])
            }
        }
        */
        
        let verifyEndpoint = KoApp.default.ko_paymentRecharge
        let networkClient = KoDependencyContainer.default.ko_networkClient
        
        networkClient.ko_post(url: verifyEndpoint, parameters: data) { response in
            let verificationResult = self.ko_interpretVerificationResponse(response: response)
            completion(verificationResult)
        }
    }
    
    /// 解析验证响应
    private func ko_interpretVerificationResponse(response: KoNetworkResponse) -> [String: Any] {
        let statusCode = response.ko_code
        let isStatusSuccess = statusCode == 0
        
        if isStatusSuccess {
            if let verificationFlag = response.ko_data as? Bool {
                if verificationFlag == true {
                    return ["result": true, "code": 0, "resp": response]
                }
            }
        }
        
        return ["result": false, "msg": "Purchase Failure", "resp": response]
    }
}
