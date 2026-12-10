import Foundation
import StoreKit

public class KoIAPMiddleware: NSObject, KoMiddlewareProtocol, SKPaymentTransactionObserver, SKProductsRequestDelegate, SKPaymentQueueDelegate {

    var ko_purchaseCallback: ((String, Any?) -> Void)?
    private let ko_repository: KoOrderRepository
    private let ko_network: KoNetworkMiddleware
    var ko_analyticsMiddleware: KoAnalyticsMiddleware?

    init(orderRepository: KoOrderRepository, network: KoNetworkMiddleware) {
        self.ko_repository = orderRepository
        self.ko_network = network
        super.init()
    }

    /// 注册支付队列观察者并处理残留事务
    func ko_start() {
        ko_registerPaymentObserver()
        ko_drainPendingTransactions()
    }

    // MARK: - KoMiddlewareProtocol

    /// 中间件动作拦截分发，使用结构化上下文替代嵌套 switch
    func ko_handle(action: KoAction, store: KoAppStore, next: @escaping (KoAction) -> Void) {
        guard case .iap(let iapAction) = action else {
            next(action)
            return
        }
        let dispatched = ko_dispatchIapAction(iapAction, next: next)
        if !dispatched {
            next(action)
        }
    }

    // MARK: - Purchase Flow

    /// 购买主流程，分阶段：能力检查 → 创建订单 → 查询商品
    func ko_startPurchase(data: [String: String], callback: ((String, Any?) -> Void)? = nil) {
        ko_purchaseCallback = callback
        let logKey = UUID().uuidString

        let canPay = SKPaymentQueue.canMakePayments()
        ko_handlePaymentAvailability(canPay, data: data, logKey: logKey, callback: callback)
        guard canPay else { return }

        ko_iapTrace(logKey: logKey, event: "start create order", resultCode: 0, result: data, code: data["goodsCode"] ?? "", orderId: "")

        ko_createOrder(data: data) { [weak self] result in
            guard let self = self else { return }
            self.ko_processCreateOrderResult(result, logKey: logKey, callback: callback)
        }
    }

    // MARK: - Create Order

    /// 向服务端请求创建订单，以函数式管道处理响应
    func ko_createOrder(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_createRecharge, parameters: data) { respon in
            let payload = respon.ko_data as? [String: Any]
            let parsed = payload.flatMap { Self.ko_parseCreateOrderPayload($0) }
            if respon.ko_code == 0, let order = parsed {
                completion(["result": order, "resp": respon])
            } else {
                let msg = respon.ko_msg.isEmpty ? "Purchase Failure" : respon.ko_msg
                completion(["msg": msg, "resp": respon])
            }
        }
    }

    /// 两阶段校验：先从 value 提取字段元组，再组装成字典
    private static func ko_parseCreateOrderPayload(_ value: [String: Any]) -> [String: Any]? {
        let orderNo = value["orderNo"] as? String
        let goodsCode = value["goodsCode"] as? String
        let paidAmount = value["paidAmount"] as? Double
        let paidCurrency = value["paidCurrency"] as? String

        let fieldsValid = (orderNo?.isEmpty == false) && (goodsCode?.isEmpty == false)
            && paidAmount != nil && paidCurrency != nil
        guard fieldsValid,
              let no = orderNo, let code = goodsCode,
              let amount = paidAmount, let currency = paidCurrency else {
            return nil
        }
        var result: [String: Any] = [:]
        result["orderNo"] = no
        result["goodsCode"] = code
        result["paidAmount"] = amount
        result["paidCurrency"] = currency
        return result
    }

    // MARK: - Verify Receipt

    /// 以状态机式条件树处理服务端验证响应
    private func ko_verifyReceipt(data: [String: String], completion: @escaping ([String: Any]) -> Void) {
        ko_network.ko_post(url: KoApp.default.ko_paymentRecharge, parameters: data) { respon in
            let isCodeOk = respon.ko_code == 0
            let isDataOk = (respon.ko_data as? Bool) == true
            let succeeded = isCodeOk && isDataOk
            if succeeded {
                completion(["result": true, "code": 0, "resp": respon])
            } else {
                completion(["result": false, "msg": "Purchase Failure", "resp": respon])
            }
        }
    }

    // MARK: - Transaction Handling

    /// 门面封装：先精确查找再降级，并确保 logUUid 存在
    private func ko_getOrder(_ transaction: SKPaymentTransaction) -> [String: Any]? {
        let username = transaction.payment.applicationUsername
        let hasUsername = username?.isEmpty == false
        let raw: [String: Any]?
        if hasUsername, let no = username {
            raw = ko_repository.ko_getOrder(byOrderNo: no)
        } else {
            raw = ko_repository.ko_getLastOrder(byGoodsCode: transaction.payment.productIdentifier)
        }
        return raw.map { ko_ensureLogKey($0) }
    }

    /// 三段职责：构建上下文 → 获取收据 → 发起验证回调
    private func ko_handlePurchased(_ transaction: SKPaymentTransaction) {
        let order = ko_getOrder(transaction) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? UUID().uuidString
        let goodsCode = transaction.payment.productIdentifier
        let orderNo = (order["orderNo"] as? String) ?? ""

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
            self.ko_handleVerifyReceiptResult(result, transaction: transaction, order: order, logKey: logKey, goodsCode: goodsCode, orderNo: orderNo)
        }
    }

    /// 策略表驱动：通过 NSError code 判断回调类型
    private func ko_handleFailed(_ transaction: SKPaymentTransaction) {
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
        let callbackArgs: (String, Any?) = isCancelled ? ("cancelled", nil) : ("failed", "Purchase Failure")
        ko_purchaseCallback?(callbackArgs.0, callbackArgs.1)
    }

    /// 按原始顺序逐个处理事务，purchased/failed 各自路由
    private func ko_paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            transactions.forEach { transaction in
                let state = transaction.transactionState
                if state == .purchased {
                    self.ko_handlePurchased(transaction)
                } else if state == .failed {
                    self.ko_handleFailed(transaction)
                }
            }
        }
    }

    // MARK: - SKPaymentTransactionObserver

    public func paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
        ko_paymentQueue(queue, updatedTransactions: transactions)
    }

    // MARK: - SKProductsRequestDelegate

    /// 层次分解：无效商品路径与正常路径各自独立处理
    public func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse) {
        let fallbackKey = UUID().uuidString
        guard let product = response.products.first else {
            ko_handleInvalidProducts(response, fallbackKey: fallbackKey)
            return
        }
        ko_submitPaymentForProduct(product, fallbackKey: fallbackKey)
    }
}

// MARK: - Private Helpers

private extension KoIAPMiddleware {

    /// 通用埋点：先组装字段 map 再写入日志仓库
    func ko_iapTrace(logKey: String, event: String, resultCode: Int, result: Any, code: String, orderId: String) {
        var fields: [String: Any] = [:]
        fields["event"] = event
        fields["resultCode"] = resultCode
        fields["result"] = result
        fields["code"] = code
        fields["orderId"] = orderId
        ko_repository.ko_logNextStep(key: logKey) { map in
            fields.forEach { map[$0.key] = $0.value }
        }
    }

    /// 记录创建订单响应结果，仅写入 event/resultCode/result/orderId 四个字段
    func ko_iapTraceCreateOrderResult(logKey: String, resp: KoResponseModel, orderNo: String) {
        ko_repository.ko_logNextStep(key: logKey) { map in
            map["event"] = "create order result"
            map["resultCode"] = resp.ko_code
            map["result"] = resp.ko_toJson()
            map["orderId"] = orderNo
        }
    }

    /// 记录开始查询商品节点，仅写入 event/resultCode/result 三个字段
    func ko_iapTraceStartQueryProduct(logKey: String) {
        ko_repository.ko_logNextStep(key: logKey) { map in
            map["event"] = "start query product"
            map["resultCode"] = 0
            map["result"] = ""
        }
    }

    /// 链式 optional map 获取本地收据 Base64 字符串
    func ko_getLocalReceiptString() -> String? {
        Bundle.main.appStoreReceiptURL
            .flatMap { try? Data(contentsOf: $0) }
            .map { $0.base64EncodedString() }
    }

    /// 分步建造验证参数字典
    func ko_iapVerifyParameters(transaction: SKPaymentTransaction, orderNo: String, payload: String) -> [String: String] {
        var params: [String: String] = [:]
        params["orderNo"] = orderNo
        params["type"] = "1"
        params["transactionId"] = transaction.transactionIdentifier ?? ""
        params["payload"] = payload
        return params
    }

    /// 按有无 orderNo 路由，直接同步删除订单记录
    func ko_removeOrderEntry(for transaction: SKPaymentTransaction, goodsCode: String) {
        let username = transaction.payment.applicationUsername
        let hasUsername = (username?.isEmpty == false)
        if hasUsername, let no = username {
            ko_repository.ko_removeOrder(byOrderNo: no)
        } else {
            ko_repository.ko_removeOrder(byGoodsCode: goodsCode)
        }
    }

    /// 注册支付队列观察者
    func ko_registerPaymentObserver() {
        SKPaymentQueue.default().add(self)
    }

    /// 处理启动时队列中的残留事务
    func ko_drainPendingTransactions() {
        let queue = SKPaymentQueue.default()
        ko_paymentQueue(queue, updatedTransactions: queue.transactions)
    }

    /// 支付能力检查分支：不可用时回调并埋点
    func ko_handlePaymentAvailability(_ canPay: Bool, data: [String: String], logKey: String, callback: ((String, Any?) -> Void)?) {
        guard !canPay else { return }
        callback?("failed", "Apple Pay is not available")
        ko_iapTrace(logKey: logKey, event: "start create order", resultCode: -1, result: "Can not make payments", code: data["goodsCode"] ?? "", orderId: "")
    }

    /// 处理创建订单网络响应，决定持久化或回调失败
    func ko_processCreateOrderResult(_ result: [String: Any], logKey: String, callback: ((String, Any?) -> Void)?) {
        guard let resp = result["resp"] as? KoResponseModel else {
            callback?("failed", nil)
            return
        }
        let serverOrder = result["result"] as? [String: Any]
        ko_iapTraceCreateOrderResult(logKey: logKey, resp: resp, orderNo: (serverOrder?["orderNo"] as? String) ?? "")

        guard let order = serverOrder else {
            let msg = result["msg"] as? String
            callback?("failed", (msg?.isEmpty == false) ? msg : nil)
            return
        }

        ko_analyticsMiddleware?.ko_ajCreateOrderEvent()
        var persisted = order
        persisted["logUUid"] = logKey
        ko_repository.ko_addOrder(persisted)
        ko_iapTraceStartQueryProduct(logKey: logKey)

        let code = (order["goodsCode"] as? String) ?? ""
        let request = SKProductsRequest(productIdentifiers: [code])
        request.delegate = self
        request.start()
    }

    /// 确保订单字典中 logUUid 非空
    func ko_ensureLogKey(_ order: [String: Any]) -> [String: Any] {
        var mutable = order
        let existing = mutable["logUUid"] as? String
        if existing?.isEmpty != false {
            mutable["logUUid"] = UUID().uuidString
        }
        return mutable
    }

    /// 处理验证收据网络响应，成功则完成事务，否则回调失败
    func ko_handleVerifyReceiptResult(_ result: [String: Any], transaction: SKPaymentTransaction, order: [String: Any], logKey: String, goodsCode: String, orderNo: String) {
        guard let resp = result["resp"] as? KoResponseModel else {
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
        if ok {
            let paidAmount = (order["paidAmount"] as? Double) ?? 0
            let paidCurrency = (order["paidCurrency"] as? String) ?? ""
            ko_analyticsMiddleware?.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
            SKPaymentQueue.default().finishTransaction(transaction)
            ko_removeOrderEntry(for: transaction, goodsCode: goodsCode)
            ko_purchaseCallback?("success", order)
        } else {
            ko_purchaseCallback?("failed", "Purchase Failed".ko_localized)
        }
    }

    /// 处理 App Store 返回无效商品的路径
    func ko_handleInvalidProducts(_ response: SKProductsResponse, fallbackKey: String) {
        ko_purchaseCallback?("failed", "There is no relevant product in the App Store")
        let invalidId = response.invalidProductIdentifiers.first ?? ""
        let order = ko_repository.ko_getLastOrder(byGoodsCode: invalidId) ?? [:]
        let logKey = (order["logUUid"] as? String) ?? fallbackKey
        ko_iapTrace(logKey: logKey, event: "query product result", resultCode: -1, result: "fail, products is empty", code: invalidId, orderId: (order["orderNo"] as? String) ?? "")
    }

    /// 查到有效商品后构建支付并提交队列
    func ko_submitPaymentForProduct(_ product: SKProduct, fallbackKey: String) {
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

    /// IAP action 分发，返回是否已处理
    @discardableResult
    func ko_dispatchIapAction(_ iapAction: KoIAPAction, next: @escaping (KoAction) -> Void) -> Bool {
        switch iapAction {
        case .createOrder(let parameters, let completion):
            ko_startPurchase(data: parameters, callback: completion)
            return true
        case .warmUp:
            ko_start()
            return true
        case .configureLogSink(let handler):
            ko_repository.ko_addLog = handler
            return true
        default:
            return false
        }
    }
}
