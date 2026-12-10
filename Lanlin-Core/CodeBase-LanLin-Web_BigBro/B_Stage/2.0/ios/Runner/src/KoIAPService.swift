// lanlin内购类

import Foundation
import StoreKit

class KoIAPService: NSObject, SKPaymentQueueDelegate  {
    static let shared = KoIAPService()
    
    var ko_purchaseCallback: ((String, Any?) -> Void)?
    
    fileprivate let ko_repository = KoOrderRepository.shared
    
    /// 启动IAP服务
    func ko_start() {
                
        let queue = SKPaymentQueue.default()
        let pendingTransactions = queue.transactions
        
        guard pendingTransactions.isEmpty else {
            paymentQueue(queue, updatedTransactions: pendingTransactions)
            queue.add(self)
            return
        }
        
        queue.add(self)
    }
    
    /// 启动购买流程
    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
                
        ko_purchaseCallback = callback
        let logUUid = UUID().uuidString
        let goodsCode = data["goodsCode"] ?? ""
        
        let logEvent: (String, Int, Any, String) -> Void = { [weak self] event, code, result, orderId in
            self?.ko_repository.ko_logNextStep(key: logUUid) { map in
                map["event"] = event
                map["resultCode"] = code
                map["result"] = result
                map["code"] = goodsCode
                map["orderId"] = orderId
            }
        }
        
        guard SKPaymentQueue.canMakePayments() else {
            logEvent("start create order", -1, "Can not make payments", "")
            callback?("failed", "Apple Pay is not available")
            return
        }
        
        logEvent("start create order", 0, data, "")
        
        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            
            guard let resp = result["resp"] as? KoResponse else { return }
            let orderDict = result["result"] as? [String: Any]
            let extractedOrderNo = (orderDict?["orderNo"] as? String) ?? ""
            
            logEvent("create order result", resp.ko_code ?? 0, resp.ko_toJson(), extractedOrderNo)
            
            guard let validOrder = orderDict else {
                let errorMsg = (result["msg"] as? String)?.isEmpty == false ? result["msg"] as? String : nil
                callback?("failed", errorMsg)
                return
            }
            
            KoAnalyticsManager.default.ko_ajCreateOrderEvent()
            var enrichedOrder = validOrder
            enrichedOrder["logUUid"] = logUUid
            self.ko_repository.ko_addOrder(enrichedOrder)
            
            logEvent("start query product", 0, "", extractedOrderNo)
            
            let productCode = (validOrder["goodsCode"] as? String) ?? ""
            let productRequest = SKProductsRequest(productIdentifiers: [productCode])
            productRequest.delegate = self
            productRequest.start()
        }
    }
    
    fileprivate func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
                
        let paymentUsername = transaction.payment.applicationUsername
        let productCode = transaction.payment.productIdentifier
        
        var candidates: [[String: Any]?] = []
        candidates.append((paymentUsername?.isEmpty == false) ? ko_repository.ko_getOrder(byOrderNo: paymentUsername!) : nil)
        candidates.append(ko_repository.ko_getLastOrder(byGoodsCode: productCode))
        
        guard var selectedOrder = candidates.first(where: { $0 != nil }) ?? nil else {
            return nil
        }
        
        let hasValidLogId = (selectedOrder["logUUid"] as? String)?.isEmpty == false
        if !hasValidLogId {
            selectedOrder["logUUid"] = UUID().uuidString
        }
        
        return selectedOrder
    }
    
    private func ko_getLocalReceiptString() -> String? {
                
        let receiptURL = Bundle.main.appStoreReceiptURL
        
        guard let validURL = receiptURL else {
            return nil
        }
        
        guard let receiptData = try? Data(contentsOf: validURL) else {
            return nil
        }
        
        let encodedString = receiptData.base64EncodedString()
        return encodedString
    }
    
    /// 处理购买成功的交易
    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
                
        let orderInfo = ko_getOrder(transaction) ?? [:]
        let logId = (orderInfo["logUUid"] as? String) ?? UUID().uuidString
        let productId = transaction.payment.productIdentifier
        let orderNumber = (orderInfo["orderNo"] as? String) ?? ""
        
        let logStep: (String, Int, Any) -> Void = { [weak self] eventName, resultCode, resultData in
            self?.ko_repository.ko_logNextStep(key: logId) { map in
                map["event"] = eventName
                map["resultCode"] = resultCode
                map["result"] = resultData
                map["code"] = productId
                map["orderId"] = orderNumber
            }
        }
        
        guard let receiptPayload = ko_getLocalReceiptString() else {
            let emptyParams = ["orderNo": orderNumber, "type": "1", "transactionId": transaction.transactionIdentifier ?? "", "payload": ""]
            logStep("payment result", -1, emptyParams)
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            SKReceiptRefreshRequest().start()
            return
        }
        
        let verifyParams = ["orderNo": orderNumber, "type": "1", "transactionId": transaction.transactionIdentifier ?? "", "payload": receiptPayload]
        
        logStep("payment result", 0, verifyParams)
        logStep("start verify receipt", 0, verifyParams)
        
        ko_verifyReceipt(data: verifyParams) { [weak self] result in
            guard let self = self else { return }
            
            guard let responseObj = result["resp"] as? KoResponse else { return }
            let verifySuccess = (result["result"] as? Bool) == true
            let responseCode = verifySuccess ? 0 : (responseObj.ko_code ?? -1)
            
            logStep("verify receipt result", responseCode, responseObj.ko_toJson())
            
            guard verifySuccess else {
                self.ko_purchaseCallback?("failed", "Purchase Failed")
                return
            }
            
            let paidAmount = (orderInfo["paidAmount"] as? Double) ?? 0
            let paidCurrency = (orderInfo["paidCurrency"] as? String) ?? ""
            KoAnalyticsManager.default.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
            
            SKPaymentQueue.default().finishTransaction(transaction)
            
            let orderKey = transaction.payment.applicationUsername
            if orderKey?.isEmpty == false {
                self.ko_repository.ko_removeOrder(byOrderNo: orderKey!)
            } else {
                self.ko_repository.ko_removeOrder(byGoodsCode: productId)
            }
            
            self.ko_purchaseCallback?("success", orderInfo)
        }
    }
    
    /// 处理购买失败的交易
    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
                
        let orderData = ko_getOrder(transaction) ?? [:]
        let traceId = (orderData["logUUid"] as? String) ?? UUID().uuidString
        let productCode = transaction.payment.productIdentifier
        let orderIdentifier = (orderData["orderNo"] as? String) ?? ""
        
        let errorNSError = transaction.error as NSError?
        let isCancelled = errorNSError?.code == SKError.paymentCancelled.rawValue
        let callbackStatus = isCancelled ? "cancelled" : "failed"
        let callbackData: Any? = isCancelled ? nil : "Purchase Failure".ko_localized
        
        SKPaymentQueue.default().finishTransaction(transaction)
        
        let usernameKey = transaction.payment.applicationUsername
        if usernameKey?.isEmpty == false {
            ko_repository.ko_removeOrder(byOrderNo: usernameKey!)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: productCode)
        }
        
        let errorDescription = transaction.error?.localizedDescription ?? ""
        let failureMessage = String(format: "fail: %@", errorDescription)
        
        ko_repository.ko_logNextStep(key: traceId) { map in
            map["event"] = "payment result"
            map["resultCode"] = -1
            map["result"] = failureMessage
            map["code"] = productCode
            map["orderId"] = orderIdentifier
        }
        
        ko_purchaseCallback?(callbackStatus, callbackData)
    }
    
    /// 处理支付队列交易状态更新
    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
                
        let purchasedList = transactions.filter { $0.transactionState == .purchased }
        let failedList = transactions.filter { $0.transactionState == .failed }
        
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            
            for tx in purchasedList {
                self.ko_handlePurchased(tx)
            }
            
            for tx in failedList {
                self.ko_handleFailed(tx)
            }
        }
    }
}

extension KoIAPService: SKProductsRequestDelegate {
    func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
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
    func paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        ko_paymentQueue(queue, updatedTransactions: transactions)
    }
}

extension KoIAPService {
    func ko_createOrder(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
                
        KoAPIClient.ko_post(KoApp.default.ko_createRecharge, parameters: data) { respon in
            let isSuccess = respon.ko_code == 0
            
            guard isSuccess, let dataDict = respon.ko_data as? [String: Any] else {
                completion(["msg": respon.ko_msg ?? "Purchase Failure", "resp": respon])
                return
            }
            
            let requiredKeys = ["orderNo", "goodsCode", "paidAmount", "paidCurrency"]
            let extractedValues = requiredKeys.compactMap { dataDict[$0] }
            
            guard extractedValues.count == requiredKeys.count,
                  let orderNo = dataDict["orderNo"] as? String, !orderNo.isEmpty,
                  let goodsCode = dataDict["goodsCode"] as? String, !goodsCode.isEmpty,
                  let paidAmount = dataDict["paidAmount"] as? Double,
                  let paidCurrency = dataDict["paidCurrency"] as? String else {
                completion(["msg": respon.ko_msg ?? "Purchase Failure", "resp": respon])
                return
            }
            
            let orderResult: [String: Any] = [
                "orderNo": orderNo,
                "goodsCode": goodsCode,
                "paidAmount": paidAmount,
                "paidCurrency": paidCurrency
            ]
            
            completion(["result": orderResult, "resp": respon])
        }
    }
    
    /// 验证购买凭证
    func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
                
        KoAPIClient.ko_post(KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            let responseCode = respon.ko_code ?? -1
            let responseData = respon.ko_data as? Bool
            
            let verificationPassed = (responseCode == 0) && (responseData == true)
            
            let resultDict: [String: Any]
            if verificationPassed {
                resultDict = ["result": true, "code": 0, "resp": respon]
            } else {
                resultDict = ["result": false, "msg": respon.ko_msg ?? "Purchase Failure", "resp": respon]
            }
            
            completion(resultDict)
        }
    }
}
