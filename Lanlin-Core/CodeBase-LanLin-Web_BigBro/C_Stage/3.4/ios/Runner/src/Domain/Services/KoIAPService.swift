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
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                SKPaymentQueue.default().add(self)
                phase = 1
                continue
            }
            if phase == 1 {
                paymentQueue(SKPaymentQueue.default(), updatedTransactions: SKPaymentQueue.default().transactions)
                phase = 2
            }
        }
    }
    
    /// 启动购买流程
    /// 功能：检查支付能力，创建订单，获取商品信息，启动购买
    /// 重构检查重点：异步操作的错误处理，状态管理，回调的统一性
    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        self.ko_purchaseCallback = callback
        let logUUid = UUID().uuidString
        if !SKPaymentQueue.canMakePayments() {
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
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                ko_repository.ko_logNextStep(key: logUUid) { map in
                    map["event"] = "start create order"
                    map["resultCode"] = 0
                    map["result"] = data
                    map["code"] = data["goodsCode"] ?? ""
                    map["orderId"] = ""
                }
                phase = 1
                continue
            }
            if phase == 1 {
                phase = 2
            }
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
    }
    
    fileprivate func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        var order: [String: Any]?
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
                    order = ko_repository.ko_getOrder(byOrderNo: orderNo)
                } else {
                    order = ko_repository.ko_getLastOrder(byGoodsCode: transaction.payment.productIdentifier)
                }
                phase = 1
                continue
            }
            if phase == 1 {
                if order != nil, (order!["logUUid"] as? String) == nil || ((order!["logUUid"] as? String)!).count == 0 {
                    order!["logUUid"] = UUID().uuidString
                }
                phase = 2
            }
        }
        return order
    }
    
    private func ko_getLocalReceiptString() -> String? {
        var phase = 0
        var receiptUrl: URL?
        var data: Data?
        while phase < 2 {
            if phase == 0 {
                receiptUrl = Bundle.main.appStoreReceiptURL
                if let url = receiptUrl {
                    data = try? Data(contentsOf: url)
                }
                phase = 1
                continue
            }
            if phase == 1 {
                if let d = data {
                    return d.base64EncodedString()
                }
                return nil
            }
        }
        return nil
    }
    
    /// 处理购买成功的交易
    /// 功能：获取凭证、验证交易、完成交易、记录分析事件
    /// 重构检查重点：交易完成的时机，错误恢复机制，状态管理
    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let uuid = (order["logUUid"] as? String) ?? UUID().uuidString
        let goodsCode = transaction.payment.productIdentifier
        let orderNo = (order["orderNo"] as? String) ?? ""
        var parameters: [String: String] = [:]
        parameters["orderNo"] = orderNo
        parameters["type"] = "1"
        parameters["transactionId"] = transaction.transactionIdentifier ?? ""
        parameters["payload"] = ""
        let payload = ko_getLocalReceiptString()
        if payload == nil {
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
        var phase = 0
        while phase < 3 {
            if phase == 0 {
                parameters["payload"] = payload ?? ""
                phase = 1
                continue
            }
            if phase == 1 {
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
                phase = 2
                continue
            }
            if phase == 2 {
                phase = 3
            }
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
                // 优先使用订单号删除，如果没有则使用商品代码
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
    }
    
    /// 处理购买失败的交易
    /// 功能：完成交易、清理订单、根据错误类型返回相应状态
    /// 重构检查重点：错误类型分类，清理逻辑，用户反馈
    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logUUid = (order["logUUid"] as? String) ?? UUID().uuidString
        var phase = 0
        while phase < 3 {
            if phase == 0 {
                self.ko_repository.ko_logNextStep(key: logUUid) { map in
                    map["event"] = "payment result"
                    map["resultCode"] = -1
                    map["result"] = "fail: " + (transaction.error?.localizedDescription ?? "")
                    map["code"] = transaction.payment.productIdentifier
                    map["orderId"] = (order["orderNo"] as? String) ?? ""
                }
                phase = 1
                continue
            }
            if phase == 1 {
                SKPaymentQueue.default().finishTransaction(transaction)
                if let orderNo = transaction.payment.applicationUsername, !orderNo.isEmpty {
                    ko_repository.ko_removeOrder(byOrderNo: orderNo)
                } else {
                    ko_repository.ko_removeOrder(byGoodsCode: transaction.payment.productIdentifier)
                }
                phase = 2
                continue
            }
            if phase == 2 {
                if let error = transaction.error as NSError? {
                    if error.code == SKError.paymentCancelled.rawValue {
                        ko_purchaseCallback?("cancelled", nil)
                    } else {
                        ko_purchaseCallback?("failed", "Purchase Failure")
                    }
                } else {
                    ko_purchaseCallback?("failed", "Purchase Failure")
                }
                phase = 3
            }
        }
    }
    
    /// 处理支付队列交易状态更新
    /// 功能：在主线程上处理交易状态变化，分发到相应的处理方法
    /// 重构检查重点：线程安全性，状态处理的完整性，错误处理
    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        DispatchQueue.main.async {
            var index = 0
            let count = transactions.count
            while index < count {
                let transaction = transactions[index]
                let state = transaction.transactionState
                if state == .purchased {
                    self.ko_handlePurchased(transaction)
                } else if state == .failed {
                    self.ko_handleFailed(transaction)
                }
                index += 1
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
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            var phase = 0
            while phase < 2 {
                if phase == 0 {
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
                    phase = 1
                    continue
                }
                if phase == 1 {
                    phase = 2
                }
            }
        }
    }
    
    /// 验证购买凭证
    /// 功能：向后端发送购买凭证进行验证，确认购买的有效性
    func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        KoDependencyContainer.default.ko_networkClient.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            var phase = 0
            while phase < 1 {
                if phase == 0 {
                    if respon.ko_code == 0, let d = respon.ko_data as? Bool, d == true {
                        completion(["result": true, "code" : 0, "resp" : respon])
                    } else {
                        completion(["result": false, "msg": "Purchase Failure", "resp" : respon])
                    }
                    phase = 1
                }
            }
        }
    }
}
