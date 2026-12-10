import Foundation
import StoreKit

class KoOrderInfoModel {
    var ko_orderNo: String = ""
    var ko_goodsCode: String = ""
    var ko_paidAmount: Double = 0
    var ko_paidCurrency: String = ""
}

class KoOrderStore {
    fileprivate var ko_orders: [KoOrderInfoModel] = []
    fileprivate let ko_ordersLock = NSLock()
    
    fileprivate init() {
        ko_orders = ko_loadOrders()
    }
    
    /// 添加订单到本地存储
    /// 功能：线程安全地将订单添加到内存和持久化存储
    /// 重构检查重点：线程安全性，存储策略，错误处理
    func ko_add(_ order: KoOrderInfoModel) {
        ko_ordersLock.lock()
        ko_orders.append(order)
        let copy = ko_orders
        ko_ordersLock.unlock()
        ko_saveOrders(copy)
    }
    
    /// 根据商品码获取订单
    /// 功能：线程安全地查找指定商品码的最新订单
    /// 重构检查重点：查找策略（为什么是last），线程安全性
    func ko_get(_ goodsCode: String) -> KoOrderInfoModel? {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return ko_orders.last(where: { $0.ko_goodsCode == goodsCode })
    }
    
    /// 根据商品码移除订单
    /// 功能：线程安全地移除指定商品码的最新订单
    /// 重构检查重点：移除策略（为什么是lastIndex），线程安全性
    func ko_remove(_ goodsCode: String) {
        ko_ordersLock.lock()
        if let index = ko_orders.lastIndex(where: { $0.ko_goodsCode == goodsCode }) {
            ko_orders.remove(at: index)
        }
        let copy = ko_orders
        ko_ordersLock.unlock()
        ko_saveOrders(copy)
    }
    
    /// 保存订单列表到UserDefaults
    /// 功能：将订单对象列表序列化为字典数组并持久化存储
    /// 重构检查重点：序列化方式，存储容量限制，数据安全性
    fileprivate func ko_saveOrders(_ orders: [KoOrderInfoModel]) {
        let array = orders.map { order in
            ["orderNo": order.ko_orderNo,
             "goodsCode": order.ko_goodsCode,
             "paidAmount": order.ko_paidAmount,
             "paidCurrency": order.ko_paidCurrency] as [String : Any]
        }
        UserDefaults.standard.set(array, forKey: "PayOrders")
    }
    
    /// 从UserDefaults加载订单列表
    /// 功能：反序列化存储的订单数据为订单对象列表
    /// 重构检查重点：反序列化错误处理，数据验证，默认值合理性
    fileprivate func ko_loadOrders() -> [KoOrderInfoModel] {
        guard let array = UserDefaults.standard.array(forKey: "PayOrders") as? [[String: Any]] else {
            return []
        }
        return array.map { dict in
            let order = KoOrderInfoModel()
            order.ko_orderNo = dict["orderNo"] as? String ?? ""
            order.ko_goodsCode = dict["goodsCode"] as? String ?? ""
            order.ko_paidAmount = dict["paidAmount"] as? Double ?? 0
            order.ko_paidCurrency = dict["paidCurrency"] as? String ?? ""
            return order
        }
    }
}


class KoIAPViewModel: NSObject {
    static let `default` = KoIAPViewModel()
    
    var ko_purchaseCallback: ((String, Any?) -> Void)?
    
    fileprivate let ko_storage = KoOrderStore()
    
    fileprivate override init() {
        super.init()
        SKPaymentQueue.default().add(self)
        paymentQueue(SKPaymentQueue.default(), updatedTransactions: SKPaymentQueue.default().transactions)
    }
    
    /// 启动IAP服务
    /// 功能：占位方法，用于初始化IAP相关服务
    /// 重构检查重点：是否需要实际的初始化逻辑，方法命名的清晰性
    func ko_start() {}
    
    /// 启动购买流程
    /// 功能：检查支付能力，创建订单，获取商品信息，启动购买
    /// 重构检查重点：异步操作的错误处理，状态管理，回调的统一性
    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        self.ko_purchaseCallback = callback
        
        guard SKPaymentQueue.canMakePayments() else {
            callback?("failed", "Apple Pay is not available")
            return
        }
        callback?("started", nil)
        
        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            
            if let order = result["result"] as? KoOrderInfoModel {
                KoAnalyticsManager.default.ko_ajCreateOrderEvent()
                self.ko_storage.ko_add(order)
                let request = SKProductsRequest(productIdentifiers: [order.ko_goodsCode])
                request.delegate = self
                request.start()
            } else if let msg = result["msg"] as? String, !msg.isEmpty {
                callback?("failed", msg)
            } else {
                callback?("failed", nil)
            }
        }
    }
    
    /// 创建购买订单
    /// 功能：调用后端接口创建订单，解析返回的订单信息
    /// 重构检查重点：参数验证逻辑，错误处理，订单对象创建方式
    fileprivate func ko_createOrder(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        KoAPIClient.ko_post(KoApp.default.ko_createRecharge, parameters: data) { respon in
            if respon?.ko_code == 0, let value = respon?.ko_data as? [String: Any],
               let orderNo = value["orderNo"] as? String,
               let goodsCode = value["goodsCode"] as? String,
               let paidAmount = value["paidAmount"] as? Double,
               let paidCurrency = value["paidCurrency"] as? String,
               !orderNo.isEmpty, !goodsCode.isEmpty {
                
                let order = KoOrderInfoModel()
                order.ko_orderNo = orderNo
                order.ko_goodsCode = goodsCode
                order.ko_paidAmount = paidAmount
                order.ko_paidCurrency = paidCurrency
                completion(["result": order])
            } else {
                completion(["msg": respon?.ko_msg ?? "Purchase Failure"])
            }
        }
    }
    
    /// 验证购买凭证
    /// 功能：向后端发送购买凭证进行验证，确认购买的有效性
    /// 重构检查重点：凭证验证的安全性，错误处理，重试机制
    fileprivate func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        KoAPIClient.ko_post(KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            if let r = respon?.ko_data as? Bool, r == true {
                completion(["result": true])
            } else {
                completion(["result": false, "msg": respon?.ko_msg ?? "Purchase Failure"])
            }
        }
    }
    
    /// 获取本地购买凭证字符串
    /// 功能：从本地读取App Store购买凭证并转换为Base64字符串
    /// 重构检查重点：凭证文件存在性检查，错误处理，数据安全性
    fileprivate func ko_localReceiptString() -> String? {
        guard let receiptUrl = Bundle.main.appStoreReceiptURL,
              let data = try? Data(contentsOf: receiptUrl) else { return nil }
        return data.base64EncodedString()
    }
    
    /// 处理购买成功的交易
    /// 功能：获取凭证、验证交易、完成交易、记录分析事件
    /// 重构检查重点：交易完成的时机，错误恢复机制，状态管理
    fileprivate func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        guard let payload = ko_localReceiptString() else {
            ko_purchaseCallback?("failed", "The transaction voucher is empty")
            return
        }
        let goodsCode = transaction.payment.productIdentifier
        let order = ko_storage.ko_get(goodsCode)
        
        let parameters = ["orderNo": order?.ko_orderNo ?? "",
                          "payload": payload,
                          "type": "1",
                          "transactionId": transaction.transactionIdentifier ?? ""]
        
        ko_verifyReceipt(data: parameters) { [weak self] result in
            guard let self = self else { return }
            
            if let r = result["result"] as? Bool, r == true {
                SKPaymentQueue.default().finishTransaction(transaction)
                KoAnalyticsManager.default.ko_trackPurchase(amount: order?.ko_paidAmount ?? 0, currency: order?.ko_paidCurrency ?? "")
                self.ko_storage.ko_remove(goodsCode)
                self.ko_purchaseCallback?("success", order)
            } else {
                if order == nil || order!.ko_orderNo.isEmpty {
                    SKPaymentQueue.default().finishTransaction(transaction)
                }
                let msg = (result["msg"] as? String) ?? "Purchase Failure"
                self.ko_purchaseCallback?("failed", msg)
            }
        }
    }
    
    /// 处理购买失败的交易
    /// 功能：完成交易、清理订单、根据错误类型返回相应状态
    /// 重构检查重点：错误类型分类，清理逻辑，用户反馈
    fileprivate func ko_handleFailed(_ transaction: SKPaymentTransaction) {
        SKPaymentQueue.default().finishTransaction(transaction)
        ko_storage.ko_remove(transaction.payment.productIdentifier)
        
        if let error = transaction.error as NSError? {
            if error.code == SKError.paymentCancelled.rawValue {
                ko_purchaseCallback?("cancelled", nil)
            } else {
                ko_purchaseCallback?("failed", "Purchase Failure")
            }
        } else {
            ko_purchaseCallback?("failed", "Purchase Failure")
        }
    }
    
    /// 处理支付队列交易状态更新
    /// 功能：在主线程上处理交易状态变化，分发到相应的处理方法
    /// 重构检查重点：线程安全性，状态处理的完整性，错误处理
    fileprivate func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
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
    }
}

extension KoIAPViewModel: SKProductsRequestDelegate {
    func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        guard let product = response.products.first else {
            ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
            return
        }
        let payment = SKPayment(product: product)
        SKPaymentQueue.default().add(payment)
    }
}

extension KoIAPViewModel: SKPaymentTransactionObserver {
    func paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        ko_paymentQueue(queue, updatedTransactions: transactions)
    }
}
