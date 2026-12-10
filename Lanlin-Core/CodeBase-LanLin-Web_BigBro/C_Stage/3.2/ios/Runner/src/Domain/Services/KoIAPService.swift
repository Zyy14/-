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
    /// 功能：占位方法，用于初始化IAP相关服务
    /// 重构检查重点：是否需要实际的初始化逻辑，方法命名的清晰性
    func ko_start() {
        let queueSetup: () -> SKPaymentQueue = { [weak self] in
            guard let self = self else { return SKPaymentQueue.default() }
            let queue = SKPaymentQueue.default()
            queue.add(self)
            return queue
        }
        
        let queue = queueSetup()
        let transactions = queue.transactions
        
        paymentQueue(queue, updatedTransactions: transactions)
    }
    
    /// 启动购买流程
    /// 功能：检查支付能力，创建订单，获取商品信息，启动购买
    /// 重构检查重点：异步操作的错误处理，状态管理，回调的统一性
    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        self.ko_purchaseCallback = callback
        let logUUid = UUID().uuidString
        
        var canPay = SKPaymentQueue.canMakePayments()
        if !canPay {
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
            var hasOrder = false
            if let _ = result["result"] as? [String: Any] {
                hasOrder = true
            }
            
            if hasOrder {
                let order = result["result"] as! [String: Any]
                let orderNo = (order["orderNo"] as? String) ?? ""
                self.ko_repository.ko_logNextStep(key: logUUid) { map in
                    map["event"] = "create order result"
                    map["resultCode"] = resp.ko_code
                    map["result"] = resp.ko_toJson()
                    map["orderId"] = orderNo
                }
                
                ko_analyticsService.ko_ajCreateOrderEvent()
                var mOrder: [String: Any] = [:]
                for (key, value) in order {
                    mOrder[key] = value
                }
                mOrder["logUUid"] = logUUid
                self.ko_repository.ko_addOrder(mOrder)
                
                self.ko_repository.ko_logNextStep(key: logUUid) { map in
                    map["event"] = "start query product"
                    map["resultCode"] = 0
                    map["result"] = ""
                }
                
                let code = (order["goodsCode"] as? String) ?? ""
                let identifiers = Set([code])
                let request = SKProductsRequest(productIdentifiers: identifiers)
                request.delegate = self
                request.start()
            } else {
                self.ko_repository.ko_logNextStep(key: logUUid) { map in
                    map["event"] = "create order result"
                    map["resultCode"] = resp.ko_code
                    map["result"] = resp.ko_toJson()
                    map["orderId"] = ""
                }
                
                var errorMessage: String?
                if let msg = result["msg"] as? String {
                    if !msg.isEmpty {
                        errorMessage = msg
                    }
                }
                
                if let msg = errorMessage {
                    callback?("failed", msg)
                } else {
                    callback?("failed", nil)
                }
            }
        }
    }
    
    fileprivate func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        var order: [String: Any]?
        
        let username = transaction.payment.applicationUsername
        var hasUsername = false
        if let un = username {
            if !un.isEmpty {
                hasUsername = true
            }
        }
        
        if hasUsername {
            order = ko_repository.ko_getOrder(byOrderNo: username!)
        } else {
            let productId = transaction.payment.productIdentifier
            order = ko_repository.ko_getLastOrder(byGoodsCode: productId)
        }
        
        var needsUUID = false
        if let od = order {
            if let logId = od["logUUid"] as? String {
                if logId.count == 0 {
                    needsUUID = true
                }
            } else {
                needsUUID = true
            }
        }
        
        if needsUUID {
            order!["logUUid"] = UUID().uuidString
        }
        
        return order
    }
    
    private func ko_getLocalReceiptString() -> String? {
        let bundle = Bundle.main
        let receiptUrl = bundle.appStoreReceiptURL
        
        var hasUrl = false
        if receiptUrl != nil {
            hasUrl = true
        }
        
        if !hasUrl {
            return nil
        }
        
        var data: Data?
        do {
            data = try Data(contentsOf: receiptUrl!)
        } catch {
            return nil
        }
        
        var result: String?
        if let d = data {
            result = d.base64EncodedString()
        }
        
        return result
    }
    
    /// 处理购买成功的交易
    /// 功能：获取凭证、验证交易、完成交易、记录分析事件
    /// 重构检查重点：交易完成的时机，错误恢复机制，状态管理
    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let uuid = (order["logUUid"] as? String) ?? UUID().uuidString
        let goodsCode = transaction.payment.productIdentifier
        let orderNo = (order["orderNo"] as? String) ?? ""
        
        let createLogClosure: ([String: Any]) -> ((inout [String: Any]) -> Void) = { params in
            return { map in
                map["event"] = params["event"]
                map["resultCode"] = params["resultCode"]
                map["result"] = params["result"]
                map["code"] = params["code"]
                map["orderId"] = params["orderId"]
            }
        }
        
        var paramBuilder: [String: String] = [:]
        var builderSteps: [(inout [String: String]) -> Void] = []
        
        builderSteps.append({ params in params["orderNo"] = orderNo })
        builderSteps.append({ params in params["type"] = "1" })
        builderSteps.append({ params in params["transactionId"] = transaction.transactionIdentifier ?? "" })
        builderSteps.append({ params in params["payload"] = "" })
        
        for step in builderSteps {
            step(&paramBuilder)
        }
        
        let payload = ko_getLocalReceiptString()
        var payloadState = 0
        if let _ = payload {
            payloadState = 1
        }
        
        if payloadState == 0 {
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            SKReceiptRefreshRequest().start()
            var logParams: [String: Any] = [:]
            logParams["event"] = "payment result"
            logParams["resultCode"] = -1
            logParams["result"] = paramBuilder
            logParams["code"] = goodsCode
            logParams["orderId"] = orderNo
            let logAction = createLogClosure(logParams)
            ko_repository.ko_logNextStep(key: uuid, action: logAction)
            return
        }
        
        paramBuilder["payload"] = payload!
        
        var successParams: [String: Any] = [:]
        successParams["event"] = "payment result"
        successParams["resultCode"] = 0
        successParams["result"] = paramBuilder
        successParams["code"] = goodsCode
        successParams["orderId"] = orderNo
        let successLog = createLogClosure(successParams)
        ko_repository.ko_logNextStep(key: uuid, action: successLog)
        
        var verifyParams: [String: Any] = [:]
        verifyParams["event"] = "start verify receipt"
        verifyParams["resultCode"] = 0
        verifyParams["result"] = paramBuilder
        verifyParams["code"] = goodsCode
        verifyParams["orderId"] = orderNo
        let verifyStartLog = createLogClosure(verifyParams)
        ko_repository.ko_logNextStep(key: uuid, action: verifyStartLog)
        
        ko_verifyReceipt(data: paramBuilder) { [weak self] result in
            guard let self = self else { return }
            
            let resp = result["resp"] as! KoNetworkResponse
            var verifySuccess = false
            if let r = result["result"] as? Bool {
                if r == true {
                    verifySuccess = true
                }
            }
            
            var logState = verifySuccess ? 1 : 2
            
            while logState != 0 {
                switch logState {
                case 1:
                    var successResultParams: [String: Any] = [:]
                    successResultParams["event"] = "verify receipt result"
                    successResultParams["resultCode"] = 0
                    successResultParams["result"] = resp.ko_toJson()
                    successResultParams["code"] = goodsCode
                    successResultParams["orderId"] = orderNo
                    let successResultLog = createLogClosure(successResultParams)
                    self.ko_repository.ko_logNextStep(key: uuid, action: successResultLog)
                    logState = 0
                case 2:
                    let code = resp.ko_code ?? -1
                    var failResultParams: [String: Any] = [:]
                    failResultParams["event"] = "verify receipt result"
                    failResultParams["resultCode"] = code
                    failResultParams["result"] = resp.ko_toJson()
                    failResultParams["code"] = goodsCode
                    failResultParams["orderId"] = orderNo
                    let failResultLog = createLogClosure(failResultParams)
                    self.ko_repository.ko_logNextStep(key: uuid, action: failResultLog)
                    logState = 0
                default:
                    logState = 0
                }
            }
            
            if verifySuccess {
                var pipeline: [() -> Void] = []
                
                let trackStep: () -> Void = { [weak self] in
                    guard let self = self else { return }
                    let amount = (order["paidAmount"] as? Double) ?? 0.0
                    let currency = (order["paidCurrency"] as? String) ?? ""
                    self.ko_analyticsService.ko_trackPurchase(amount: amount, currency: currency)
                }
                
                let finishStep: () -> Void = {
                    SKPaymentQueue.default().finishTransaction(transaction)
                }
                
                let cleanupStep: () -> Void = { [weak self] in
                    guard let self = self else { return }
                    let username = transaction.payment.applicationUsername
                    var canUseUsername = false
                    if let un = username {
                        if !un.isEmpty {
                            canUseUsername = true
                        }
                    }
                    
                    if canUseUsername {
                        self.ko_repository.ko_removeOrder(byOrderNo: username!)
                    } else {
                        self.ko_repository.ko_removeOrder(byGoodsCode: goodsCode)
                    }
                }
                
                let callbackStep: () -> Void = { [weak self] in
                    guard let self = self else { return }
                    self.ko_purchaseCallback?("success", order)
                }
                
                pipeline.append(trackStep)
                pipeline.append(finishStep)
                pipeline.append(cleanupStep)
                pipeline.append(callbackStep)
                
                var idx = 0
                while idx < pipeline.count {
                    let action = pipeline[idx]
                    action()
                    idx += 1
                }
            } else {
                let failText = "Purchase Failed"
                let localizedMsg = KoStringUtil.ko_localized(text: failText)
                self.ko_purchaseCallback?("failed", localizedMsg)
            }
        }
    }
    
    /// 处理购买失败的交易
    /// 功能：完成交易、清理订单、根据错误类型返回相应状态
    /// 重构检查重点：错误类型分类，清理逻辑，用户反馈
    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logUUid = (order["logUUid"] as? String) ?? UUID().uuidString
        
        var errorDesc = ""
        if let err = transaction.error {
            errorDesc = err.localizedDescription
        }
        let resultMsg = String(format: "fail: %@", errorDesc)
        
        self.ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "payment result"
            map["resultCode"] = -1
            map["result"] = resultMsg
            map["code"] = transaction.payment.productIdentifier
            map["orderId"] = (order["orderNo"] as? String) ?? ""
        }
        
        SKPaymentQueue.default().finishTransaction(transaction)
        
        let username = transaction.payment.applicationUsername
        var hasUsername = false
        if let un = username {
            if !un.isEmpty {
                hasUsername = true
            }
        }
        
        if hasUsername {
            ko_repository.ko_removeOrder(byOrderNo: username!)
        } else {
            let productId = transaction.payment.productIdentifier
            ko_repository.ko_removeOrder(byGoodsCode: productId)
        }
        
        var callbackState = 0
        if let error = transaction.error as NSError? {
            let cancelCode = SKError.paymentCancelled.rawValue
            if error.code == cancelCode {
                callbackState = 1
            } else {
                callbackState = 2
            }
        } else {
            callbackState = 2
        }
        
        if callbackState == 1 {
            ko_purchaseCallback?("cancelled", nil)
        } else {
            ko_purchaseCallback?("failed", "Purchase Failure")
        }
    }
    
    /// 处理支付队列交易状态更新
    /// 功能：在主线程上处理交易状态变化，分发到相应的处理方法
    /// 重构检查重点：线程安全性，状态处理的完整性，错误处理
    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        let mainQueue = DispatchQueue.main
        
        mainQueue.async { [weak self] in
            guard let self = self else { return }
            
            let handlerMap: [SKPaymentTransactionState: (SKPaymentTransaction) -> Void] = [
                .purchased: { [weak self] txn in
                    guard let self = self else { return }
                    self.ko_handlePurchased(txn)
                },
                .failed: { [weak self] txn in
                    guard let self = self else { return }
                    self.ko_handleFailed(txn)
                }
            ]
            
            var processList: [(SKPaymentTransaction, (SKPaymentTransaction) -> Void)] = []
            
            for transaction in transactions {
                let state = transaction.transactionState
                if let handler = handlerMap[state] {
                    processList.append((transaction, handler))
                }
            }
            
            var index = 0
            let total = processList.count
            while index < total {
                let item = processList[index]
                let txn = item.0
                let handler = item.1
                handler(txn)
                index += 1
            }
        }
    }
}

extension KoIAPService: SKProductsRequestDelegate {
    public func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        let uuid = UUID().uuidString
        let products = response.products
        let product = products.first
        
        var hasProduct = false
        if product != nil {
            hasProduct = true
        }
        
        if !hasProduct {
            ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
            
            let invalidIds = response.invalidProductIdentifiers
            let firstInvalid = invalidIds.first ?? ""
            let order = ko_repository.ko_getLastOrder(byGoodsCode: firstInvalid) ?? [:]
            let logUUid = (order["logUUid"] as? String) ?? uuid
            
            self.ko_repository.ko_logNextStep(key: logUUid) { map in
                map["event"] = "query product result"
                map["resultCode"] = -1
                map["result"] = "fail, products is empty"
                map["code"] = firstInvalid
                map["orderId"] = (order["orderNo"] as? String) ?? ""
            }
            return
        }
        
        let validProduct = product!
        let productId = validProduct.productIdentifier
        let order = ko_repository.ko_getLastOrder(byGoodsCode: productId) ?? [:]
        let logUUid = (order["logUUid"] as? String) ?? uuid
        
        self.ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "query product result"
            map["resultCode"] = 0
            map["result"] = "success"
            map["code"] = productId
            map["orderId"] = (order["orderNo"] as? String) ?? ""
        }
        
        self.ko_repository.ko_logNextStep(key: logUUid) { map in
            map["event"] = "start payment"
            map["resultCode"] = 0
            map["result"] = ""
            map["code"] = productId
            map["orderId"] = (order["orderNo"] as? String) ?? ""
        }
        
        let payment = SKMutablePayment(product: validProduct)
        let latestOrder = ko_repository.ko_getLastOrder(byGoodsCode: productId)
        var orderNo = ""
        if let od = latestOrder {
            if let no = od["orderNo"] as? String {
                orderNo = no
            }
        }
        payment.applicationUsername = orderNo
        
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
        let client = KoDependencyContainer.default.ko_networkClient
        let url = KoApp.default.ko_createRecharge
        
        client.ko_post(url: url, parameters: data) { respon in
            var validState = 0
            
            if respon.ko_code == 0 {
                if let value = respon.ko_data as? [String: Any] {
                    if let orderNo = value["orderNo"] as? String,
                       let goodsCode = value["goodsCode"] as? String,
                       let paidAmount = value["paidAmount"] as? Double,
                       let paidCurrency = value["paidCurrency"] as? String {
                        
                        if !orderNo.isEmpty && !goodsCode.isEmpty {
                            validState = 1
                        }
                    }
                }
            }
            
            if validState == 1 {
                let value = respon.ko_data as! [String: Any]
                var order: [String: Any] = [:]
                order["orderNo"] = value["orderNo"] as! String
                order["goodsCode"] = value["goodsCode"] as! String
                order["paidAmount"] = value["paidAmount"] as! Double
                order["paidCurrency"] = value["paidCurrency"] as! String
                
                var result: [String: Any] = [:]
                result["result"] = order
                result["resp"] = respon
                completion(result)
            } else {
                var errorMsg = "Purchase Failure"
                if respon.ko_msg.count > 0 {
                    errorMsg = respon.ko_msg
                }
                
                var errorResult: [String: Any] = [:]
                errorResult["msg"] = errorMsg
                errorResult["resp"] = respon
                completion(errorResult)
            }
        }
    }
    
    /// 验证购买凭证
    /// 功能：向后端发送购买凭证进行验证，确认购买的有效性
    func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        let client = KoDependencyContainer.default.ko_networkClient
        let url = KoApp.default.ko_paymentRecharge
        
        client.ko_post(url: url, parameters: data) { respon in
            var isValid = false
            
            if respon.ko_code == 0 {
                if let d = respon.ko_data as? Bool {
                    if d == true {
                        isValid = true
                    }
                }
            }
            
            if isValid {
                var successResult: [String: Any] = [:]
                successResult["result"] = true
                successResult["code"] = 0
                successResult["resp"] = respon
                completion(successResult)
            } else {
                var failResult: [String: Any] = [:]
                failResult["result"] = false
                failResult["msg"] = "Purchase Failure"
                failResult["resp"] = respon
                completion(failResult)
            }
        }
    }
}
