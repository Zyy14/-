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
    
    /// 启动IAP服务
    func ko_start() {
        ko_registerObserver()
        ko_processExistingTransactions()
    }
    
    /// Register payment queue observer
    private func ko_registerObserver() {
        let queue = SKPaymentQueue.default()
        queue.add(self)
    }
    
    /// Process existing transactions
    private func ko_processExistingTransactions() {
        let queue = SKPaymentQueue.default()
        let transactions = queue.transactions
        ko_paymentQueue(queue, updatedTransactions: transactions)
    }
    
    /// 启动购买流程
    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        ko_purchaseCallback = callback
        
        let purchaseID = UUID().uuidString
        let paymentAvailable = SKPaymentQueue.canMakePayments()
        
        if !paymentAvailable {
            ko_handlePaymentUnavailable(callback: callback, logID: purchaseID, data: data)
            return
        }
        
        ko_logPurchaseStart(logID: purchaseID, data: data)
        ko_initiateOrderCreation(data: data, logID: purchaseID)
    }
    
    /// Handle payment unavailable
    private func ko_handlePaymentUnavailable(callback: ((String, Any?) -> Void)?, logID: String, data: [String: String]) {
        let errorMsg = "Apple Pay is not available"
        callback?("failed", errorMsg)
        
        let goodsCode = data["goodsCode"] ?? ""
        ko_repository.ko_logNextStep(key: logID) { map in
            map["event"] = "start create order"
            map["resultCode"] = -1
            map["result"] = "Can not make payments"
            map["code"] = goodsCode
            map["orderId"] = ""
        }
    }
    
    /// Log purchase start
    private func ko_logPurchaseStart(logID: String, data: [String: String]) {
        let goodsCode = data["goodsCode"] ?? ""
        ko_repository.ko_logNextStep(key: logID) { map in
            map["event"] = "start create order"
            map["resultCode"] = 0
            map["result"] = data
            map["code"] = goodsCode
            map["orderId"] = ""
        }
    }
    
    /// Initiate order creation
    private func ko_initiateOrderCreation(data: [String: String], logID: String) {
        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            self.ko_processOrderCreationResult(result: result, logID: logID)
        }
    }
    
    /// Process order creation result
    private func ko_processOrderCreationResult(result: [String: Any], logID: String) {
        let response = result["resp"] as! KoNetworkResponse
        let orderData = result["result"] as? [String: Any]
        
        ko_logOrderCreationResult(response: response, order: orderData, logID: logID)
        
        if orderData != nil {
            ko_handleSuccessfulOrderCreation(order: orderData!, logID: logID)
        } else {
            ko_handleFailedOrderCreation(result: result)
        }
    }
    
    /// Log order creation result
    private func ko_logOrderCreationResult(response: KoNetworkResponse, order: [String: Any]?, logID: String) {
        let orderNo = (order?["orderNo"] as? String) ?? ""
        let responseCode = response.ko_code
        let responseJson = response.ko_toJson()
        
        ko_repository.ko_logNextStep(key: logID) { map in
            map["event"] = "create order result"
            map["resultCode"] = responseCode
            map["result"] = responseJson
            map["orderId"] = orderNo
        }
    }
    
    /// Handle successful order creation
    private func ko_handleSuccessfulOrderCreation(order: [String: Any], logID: String) {
        ko_analyticsService.ko_ajCreateOrderEvent()
        
        var enrichedOrder = order
        enrichedOrder["logUUid"] = logID
        ko_repository.ko_addOrder(enrichedOrder)
        
        ko_repository.ko_logNextStep(key: logID) { map in
            map["event"] = "start query product"
            map["resultCode"] = 0
            map["result"] = ""
        }
        
        let goodsCode = (order["goodsCode"] as? String) ?? ""
        ko_queryProduct(code: goodsCode)
    }
    
    /// Query product
    private func ko_queryProduct(code: String) {
        let productIDs: Set<String> = [code]
        let productRequest = SKProductsRequest(productIdentifiers: productIDs)
        productRequest.delegate = self
        productRequest.start()
    }
    
    /// Handle failed order creation
    private func ko_handleFailedOrderCreation(result: [String: Any]) {
        let errorMsg = result["msg"] as? String
        let msgLength = errorMsg?.count ?? 0
        let hasMessage = (msgLength > 0)
        
        if hasMessage {
            ko_purchaseCallback?("failed", errorMsg)
        } else {
            ko_purchaseCallback?("failed", nil)
        }
    }
    
    fileprivate func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        var foundOrder = ko_findOrderFromTransaction(transaction)
        
        if foundOrder != nil {
            let needsUUID = ko_shouldAssignNewUUID(order: foundOrder!)
            if needsUUID {
                foundOrder!["logUUid"] = UUID().uuidString
            }
        }
        
        return foundOrder
    }
    
    /// Find order from transaction
    private func ko_findOrderFromTransaction(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        let payment = transaction.payment
        let orderNo = payment.applicationUsername
        let productID = payment.productIdentifier
        
        let hasOrderNo = (orderNo != nil) && !orderNo!.isEmpty
        
        if hasOrderNo {
            return ko_repository.ko_getOrder(byOrderNo: orderNo!)
        } else {
            return ko_repository.ko_getLastOrder(byGoodsCode: productID)
        }
    }
    
    /// Check if should assign new UUID
    private func ko_shouldAssignNewUUID(order: [String: Any]) -> Bool {
        let existingUUID = order["logUUid"] as? String
        
        if existingUUID == nil {
            return true
        }
        
        let uuidLength = existingUUID!.count
        return (uuidLength == 0)
    }
    
    private func ko_getLocalReceiptString() -> String? {
        let bundle = Bundle.main
        let receiptURL = bundle.appStoreReceiptURL
        
        if receiptURL == nil {
            return nil
        }
        
        let receiptData = try? Data(contentsOf: receiptURL!)
        if receiptData == nil {
            return nil
        }
        
        return receiptData!.base64EncodedString()
    }
    
    /// 处理购买成功的交易
    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let orderData = ko_getOrder(transaction) ?? [:]
        let purchaseLogID = (orderData["logUUid"] as? String) ?? UUID().uuidString
        let payment = transaction.payment
        let productID = payment.productIdentifier
        let orderNumber = (orderData["orderNo"] as? String) ?? ""
        let transactionID = transaction.transactionIdentifier ?? ""
        
        var verifyParams: [String: String] = [:]
        verifyParams["orderNo"] = orderNumber
        verifyParams["type"] = "1"
        verifyParams["transactionId"] = transactionID
        verifyParams["payload"] = ""
        
        let receiptString = ko_getLocalReceiptString()
        if receiptString == nil {
            let errorMsg = "The transaction voucher is empty"
            ko_purchaseCallback?("failed", errorMsg)
            
            SKReceiptRefreshRequest().start()
            
            ko_repository.ko_logNextStep(key: purchaseLogID) { map in
                map["event"] = "payment result"
                map["resultCode"] = -1
                map["result"] = verifyParams
                map["code"] = productID
                map["orderId"] = orderNumber
            }
            return
        }
        
        verifyParams["payload"] = receiptString!
        
        ko_repository.ko_logNextStep(key: purchaseLogID) { map in
            map["event"] = "payment result"
            map["resultCode"] = 0
            map["result"] = verifyParams
            map["code"] = productID
            map["orderId"] = orderNumber
        }
        
        ko_repository.ko_logNextStep(key: purchaseLogID) { map in
            map["event"] = "start verify receipt"
            map["resultCode"] = 0
            map["result"] = verifyParams
            map["code"] = productID
            map["orderId"] = orderNumber
        }
        
        ko_verifyReceipt(data: verifyParams) { [weak self] verifyResult in
            guard let self = self else { return }
            
            let response = verifyResult["resp"] as! KoNetworkResponse
            let verificationResult = verifyResult["result"] as? Bool
            let isVerified = (verificationResult == true)
            
            if isVerified {
                let responseJson = response.ko_toJson()
                self.ko_repository.ko_logNextStep(key: purchaseLogID) { map in
                    map["event"] = "verify receipt result"
                    map["resultCode"] = 0
                    map["result"] = responseJson
                    map["code"] = productID
                    map["orderId"] = orderNumber
                }
            } else {
                let errorCode = response.ko_code ?? -1
                let responseJson = response.ko_toJson()
                self.ko_repository.ko_logNextStep(key: purchaseLogID) { map in
                    map["event"] = "verify receipt result"
                    map["resultCode"] = errorCode
                    map["result"] = responseJson
                    map["code"] = productID
                    map["orderId"] = orderNumber
                }
            }
            
            if isVerified {
                let amount = (orderData["paidAmount"] as? Double) ?? 0
                let currency = (orderData["paidCurrency"] as? String) ?? ""
                self.ko_analyticsService.ko_trackPurchase(amount: amount, currency: currency)
                
                let paymentQueue = SKPaymentQueue.default()
                paymentQueue.finishTransaction(transaction)
                
                let orderNo = payment.applicationUsername
                let hasOrderNo = (orderNo != nil) && !orderNo!.isEmpty
                
                if hasOrderNo {
                    self.ko_repository.ko_removeOrder(byOrderNo: orderNo!)
                } else {
                    self.ko_repository.ko_removeOrder(byGoodsCode: productID)
                }
                
                self.ko_purchaseCallback?("success", orderData)
            } else {
                let failureMsg = "Purchase Failed".ko_localized
                self.ko_purchaseCallback?("failed", failureMsg)
            }
        }
    }
    
    /// 处理购买失败的交易
    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        let orderData = ko_getOrder(transaction) ?? [:]
        let logID = (orderData["logUUid"] as? String) ?? UUID().uuidString
        
        ko_logFailedTransaction(transaction: transaction, logID: logID, order: orderData)
        ko_finalizeFailedTransaction(transaction)
        ko_notifyPurchaseFailure(error: transaction.error)
    }
    
    /// Log failed transaction
    private func ko_logFailedTransaction(transaction: SKPaymentTransaction, logID: String, order: [String: Any]) {
        let productID = transaction.payment.productIdentifier
        let errorDesc = transaction.error?.localizedDescription ?? ""
        let resultMsg = String(format: "fail: %@", errorDesc)
        let orderNo = (order["orderNo"] as? String) ?? ""
        
        ko_repository.ko_logNextStep(key: logID) { map in
            map["event"] = "payment result"
            map["resultCode"] = -1
            map["result"] = resultMsg
            map["code"] = productID
            map["orderId"] = orderNo
        }
    }
    
    /// Finalize failed transaction
    private func ko_finalizeFailedTransaction(_ transaction: SKPaymentTransaction) {
        let queue = SKPaymentQueue.default()
        queue.finishTransaction(transaction)
        
        let payment = transaction.payment
        let orderNo = payment.applicationUsername
        let productID = payment.productIdentifier
        
        let hasOrderNo = (orderNo != nil) && !orderNo!.isEmpty
        if hasOrderNo {
            ko_repository.ko_removeOrder(byOrderNo: orderNo!)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: productID)
        }
    }
    
    /// Notify purchase failure
    private func ko_notifyPurchaseFailure(error: Error?) {
        let nsError = error as NSError?
        
        if nsError == nil {
            ko_purchaseCallback?("failed", "Purchase Failure")
            return
        }
        
        let errorCode = nsError!.code
        let cancelCode = SKError.paymentCancelled.rawValue
        let wasCancelled = (errorCode == cancelCode)
        
        if wasCancelled {
            ko_purchaseCallback?("cancelled", nil)
        } else {
            ko_purchaseCallback?("failed", "Purchase Failure")
        }
    }
    
    /// 处理支付队列交易状态更新
    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        DispatchQueue.main.async {
            self.ko_processTransactionsSequentially(transactions: transactions)
        }
    }
    
    /// Process transactions sequentially
    private func ko_processTransactionsSequentially(transactions: [SKPaymentTransaction]) {
        var index = 0
        let totalCount = transactions.count
        
        while index < totalCount {
            let transaction = transactions[index]
            ko_dispatchTransactionByState(transaction: transaction)
            index = index + 1
        }
    }
    
    /// Dispatch transaction by state
    private func ko_dispatchTransactionByState(transaction: SKPaymentTransaction) {
        let state = transaction.transactionState
        
        let isPurchased = (state == .purchased)
        let isFailed = (state == .failed)
        
        if isPurchased {
            ko_handlePurchased(transaction)
        } else if isFailed {
            ko_handleFailed(transaction)
        }
    }
}

extension KoIAPService: SKProductsRequestDelegate {
    
    public func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        let productList = response.products
        let hasProducts = !productList.isEmpty
        
        if !hasProducts {
            ko_handleProductNotFound(response: response)
        } else {
            let targetProduct = productList.first!
            ko_handleProductFound(product: targetProduct)
        }
    }
    
    /// Handle product not found
    private func ko_handleProductNotFound(response: SKProductsResponse) {
        let errorMsg = "There is no relevant product in the App Store"
        ko_purchaseCallback?("failed", errorMsg)
        
        let invalidIDs = response.invalidProductIdentifiers
        let invalidCode = invalidIDs.first ?? ""
        let orderData = ko_repository.ko_getLastOrder(byGoodsCode: invalidCode) ?? [:]
        let logID = (orderData["logUUid"] as? String) ?? UUID().uuidString
        let orderNo = (orderData["orderNo"] as? String) ?? ""
        
        ko_repository.ko_logNextStep(key: logID) { map in
            map["event"] = "query product result"
            map["resultCode"] = -1
            map["result"] = "fail, products is empty"
            map["code"] = invalidCode
            map["orderId"] = orderNo
        }
    }
    
    /// Handle product found
    private func ko_handleProductFound(product: SKProduct) {
        let productID = product.productIdentifier
        let orderData = ko_repository.ko_getLastOrder(byGoodsCode: productID) ?? [:]
        let logID = (orderData["logUUid"] as? String) ?? UUID().uuidString
        let orderNo = (orderData["orderNo"] as? String) ?? ""
        
        ko_logProductQuerySuccess(logID: logID, code: productID, orderNo: orderNo)
        ko_addProductToPaymentQueue(product: product, orderNo: orderNo)
    }
    
    /// Log product query success
    private func ko_logProductQuerySuccess(logID: String, code: String, orderNo: String) {
        ko_repository.ko_logNextStep(key: logID) { map in
            map["event"] = "query product result"
            map["resultCode"] = 0
            map["result"] = "success"
            map["code"] = code
            map["orderId"] = orderNo
        }
        
        ko_repository.ko_logNextStep(key: logID) { map in
            map["event"] = "start payment"
            map["resultCode"] = 0
            map["result"] = ""
            map["code"] = code
            map["orderId"] = orderNo
        }
    }
    
    /// Add product to payment queue
    private func ko_addProductToPaymentQueue(product: SKProduct, orderNo: String) {
        let payment = SKMutablePayment(product: product)
        let orderNoLength = orderNo.count
        let hasOrderNo = (orderNoLength > 0)
        
        if hasOrderNo {
            payment.applicationUsername = orderNo
        }
        
        let queue = SKPaymentQueue.default()
        queue.add(payment)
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
        let createURL = KoApp.default.ko_createRecharge
        
        networkClient.ko_post(url: createURL, parameters: data) { response in
            let parseResult = self.ko_parseCreateOrderResponse(response: response)
            
            if parseResult.isValid {
                let resultMap = self.ko_buildOrderSuccessMap(order: parseResult.order, response: response)
                completion(resultMap)
            } else {
                let errorMap = self.ko_buildOrderErrorMap(response: response)
                completion(errorMap)
            }
        }
    }
    
    /// Parse create order response
    private func ko_parseCreateOrderResponse(response: KoNetworkResponse) -> (isValid: Bool, order: [String: Any]) {
        let responseCode = response.ko_code
        let isSuccess = (responseCode == 0)
        
        if !isSuccess {
            return (isValid: false, order: [:])
        }
        
        let dataValue = response.ko_data as? [String: Any]
        if dataValue == nil {
            return (isValid: false, order: [:])
        }
        
        let orderNo = dataValue!["orderNo"] as? String
        let goodsCode = dataValue!["goodsCode"] as? String
        let paidAmount = dataValue!["paidAmount"] as? Double
        let paidCurrency = dataValue!["paidCurrency"] as? String
        
        let hasOrderNo = (orderNo != nil) && !orderNo!.isEmpty
        let hasGoodsCode = (goodsCode != nil) && !goodsCode!.isEmpty
        let allFieldsValid = hasOrderNo && hasGoodsCode && (paidAmount != nil) && (paidCurrency != nil)
        
        if !allFieldsValid {
            return (isValid: false, order: [:])
        }
        
        var orderData: [String: Any] = [:]
        orderData["orderNo"] = orderNo!
        orderData["goodsCode"] = goodsCode!
        orderData["paidAmount"] = paidAmount!
        orderData["paidCurrency"] = paidCurrency!
        
        return (isValid: true, order: orderData)
    }
    
    /// Build order success map
    private func ko_buildOrderSuccessMap(order: [String: Any], response: KoNetworkResponse) -> [String: Any] {
        var result: [String: Any] = [:]
        result["result"] = order
        result["resp"] = response
        return result
    }
    
    /// Build order error map
    private func ko_buildOrderErrorMap(response: KoNetworkResponse) -> [String: Any] {
        let message = response.ko_msg
        let messageLength = message.count
        let hasMessage = (messageLength > 0)
        let errorMsg = hasMessage ? message : "Purchase Failure"
        
        var result: [String: Any] = [:]
        result["msg"] = errorMsg
        result["resp"] = response
        return result
    }
    
    /// 验证购买凭证
    func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        let networkClient = KoDependencyContainer.default.ko_networkClient
        let verifyURL = KoApp.default.ko_paymentRecharge
        
        networkClient.ko_post(url: verifyURL, parameters: data) { response in
            let isVerified = self.ko_parseVerifyReceiptResponse(response: response)
            let resultMap = self.ko_buildVerifyResultMap(verified: isVerified, response: response)
            completion(resultMap)
        }
    }
    
    /// Parse verify receipt response
    private func ko_parseVerifyReceiptResponse(response: KoNetworkResponse) -> Bool {
        let responseCode = response.ko_code
        let isCodeValid = (responseCode == 0)
        
        if !isCodeValid {
            return false
        }
        
        let dataValue = response.ko_data as? Bool
        let isVerified = (dataValue == true)
        return isVerified
    }
    
    /// Build verify result map
    private func ko_buildVerifyResultMap(verified: Bool, response: KoNetworkResponse) -> [String: Any] {
        var result: [String: Any] = [:]
        if verified {
            result["result"] = true
            result["code"] = 0
            result["resp"] = response
        } else {
            result["result"] = false
            result["msg"] = "Purchase Failure"
            result["resp"] = response
        }
        return result
    }
}
