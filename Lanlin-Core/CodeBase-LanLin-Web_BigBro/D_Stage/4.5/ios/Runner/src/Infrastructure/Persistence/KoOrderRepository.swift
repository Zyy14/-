//
//  KoOrderRepository.swift
//  Runner
//
//  Created by Refactor on 2025/11/03.
//
// lanlin内购类

import Foundation

/// 订单数据仓储
/// 职责：管理订单的持久化存储和内存缓存
public class KoOrderRepository {

    private var ko_orders: [[String: Any]] = []
    private let ko_ordersLock = NSLock()
    private var ko_logData: [String: [String: Any]] = [:]

    /// 持久化写入后触发的钩子列表
    private var ko_writeHooks: [() -> Void] = []

    var ko_addLog: ((String) -> Void)?

    public init() {
        ko_orders = ko_fetchPersistedOrders()
        ko_writeHooks.append { [weak self] in
            guard let self = self else { return }
            UserDefaults.standard.set(self.ko_orders, forKey: "orders")
        }
    }

    func ko_addOrder(_ order: [String: Any]) {
        ko_performOrdersLocked {
            ko_orders = ko_orders + [order]
            ko_fireWriteHooks()
        }
    }

    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_scanOrder(matchingKey: "goodsCode", value: goodsCode, fromTail: false)
        }
    }

    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_scanOrder(matchingKey: "goodsCode", value: goodsCode, fromTail: true)
        }
    }

    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_scanOrder(matchingKey: "orderNo", value: orderNo, fromTail: false)
        }
    }

    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_performOrdersLocked {
            ko_eraseFirstMatch(key: "goodsCode", value: goodsCode)
        }
    }

    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_performOrdersLocked {
            ko_eraseFirstMatch(key: "orderNo", value: orderNo)
        }
    }

    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void)) {
        let entry = ko_resolvedLogEntry(for: key, atMs: Int(Date().timeIntervalSince1970 * 1000))
        var map = entry
        action(&map)
        ko_stringifyLogResult(&map)
        ko_logData[key] = map
        ko_emitLogLine(for: map)
    }
}

private extension KoOrderRepository {

    /// 从持久化层加载订单，通过数据提供者闭包驱动
    func ko_fetchPersistedOrders() -> [[String: Any]] {
        let provider: () -> [[String: Any]] = {
            (UserDefaults.standard.array(forKey: "orders") as? [[String: Any]]) ?? []
        }
        return provider()
    }

    func ko_performOrdersLocked<T>(_ work: () -> T) -> T {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return work()
    }

    /// 触发所有注册的写入钩子
    func ko_fireWriteHooks() {
        ko_writeHooks.forEach { $0() }
    }

    /// 外观路由：按字段正向或反向扫描第一条匹配订单
    func ko_scanOrder(matchingKey field: String, value: String, fromTail: Bool) -> [String: Any]? {
        let sequence = fromTail ? Array(zip(ko_orders.indices, ko_orders).reversed()) : Array(zip(ko_orders.indices, ko_orders))
        for (_, order) in sequence {
            if (order[field] as? String) ?? "" == value {
                return order
            }
        }
        return nil
    }

    /// 删除 orders 中指定字段第一条匹配项，命中则触发写钩子
    func ko_eraseFirstMatch(key: String, value: String) {
        let matchIdx = zip(ko_orders.indices, ko_orders).first(where: { (_, o) in
            (o[key] as? String) ?? "" == value
        }).map { $0.0 }
        guard let idx = matchIdx else { return }
        var mutable = ko_orders
        mutable.remove(at: idx)
        ko_orders = mutable
        ko_fireWriteHooks()
    }

    /// 惰性取出或初始化日志条目，并推进时间戳后返回
    func ko_resolvedLogEntry(for key: String, atMs currentTm: Int) -> [String: Any] {
        if ko_logData[key] == nil {
            let defaults: [String: Any] = ["event": "", "resultCode": 0,
                                           "result": "", // 结果内容，尽量具体
                                           "code": "", // 商品的productId
                                           "orderId": "", "durationTime": 0,
                                           "elapsedTime": 0, "uuid": key,
                                           "tm": 0, "sec_id": 0]
            ko_logData[key] = defaults
        }
        var map = ko_logData[key]!
        let lastTm = map["tm"] as! Int
        let isFirst = lastTm == 0
        let elapsed = isFirst ? 0 : currentTm - lastTm
        let nextSecId = isFirst ? 0 : (map["sec_id"] as! Int) + 1
        map["elapsedTime"] = elapsed
        map["tm"] = currentTm
        map["sec_id"] = nextSecId
        return map
    }

    func ko_stringifyLogResult(_ map: inout [String: Any]) {
        if let result = map["result"] as? [String: Any] {
            let joined = result.map { $0 + ": " + String(describing: $1) }.joined(separator: ", ")
            map["result"] = joined
        }
    }

    func ko_emitLogLine(for map: [String: Any]) {
        if let jsonData = try? JSONSerialization.data(withJSONObject: map, options: [.fragmentsAllowed]),
           let jsonStr = String(data: jsonData, encoding: .utf8) {
            ko_addLog?(jsonStr)
        }
    }
}
