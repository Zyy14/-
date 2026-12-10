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

    var ko_addLog: ((String) -> Void)?

    public init() {
        ko_orders = Self.ko_loadOrdersFromDefaults()
    }

    func ko_addOrder(_ order: [String: Any]) {
        /* 原实现保留：
        ko_performOrdersLocked {
            ko_orders.append(order)
            ko_persistOrders()
        }
        */
        ko_performOrdersLocked {
            ko_applyOrderMutation { list in
                var updated = list
                updated.append(order)
                return updated
            }
        }
    }

    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        /* 原实现保留：
        ko_performOrdersLocked {
            ko_orders.first { (($0["goodsCode"] as? String) ?? "") == goodsCode }
        }
        */
        return ko_performOrdersLocked {
            ko_orders
                .filter { (($0["goodsCode"] as? String) ?? "") == goodsCode }
                .first
        }
    }

    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        /* 原实现保留：
        ko_performOrdersLocked {
            ko_orders.last { (($0["goodsCode"] as? String) ?? "") == goodsCode }
        }
        */
        return ko_performOrdersLocked {
            ko_orders
                .filter { (($0["goodsCode"] as? String) ?? "") == goodsCode }
                .last
        }
    }

    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        /* 原实现保留：
        ko_performOrdersLocked {
            ko_orders.first { (($0["orderNo"] as? String) ?? "") == orderNo }
        }
        */
        return ko_performOrdersLocked {
            ko_orders
                .filter { (($0["orderNo"] as? String) ?? "") == orderNo }
                .first
        }
    }

    func ko_removeOrder(byGoodsCode goodsCode: String) {
        /* 原实现保留：
        ko_performOrdersLocked {
            if let index = ko_orders.firstIndex(where: { (($0["goodsCode"] as? String) ?? "") == goodsCode }) {
                ko_orders.remove(at: index)
                ko_persistOrders()
            }
        }
        */
        ko_performOrdersLocked {
            ko_applyOrderMutation { list in
                ko_removeFirstMatch(from: list, key: "goodsCode", value: goodsCode)
            }
        }
    }

    func ko_removeOrder(byOrderNo orderNo: String) {
        /* 原实现保留：
        ko_performOrdersLocked {
            if let index = ko_orders.firstIndex(where: { (($0["orderNo"] as? String) ?? "") == orderNo }) {
                ko_orders.remove(at: index)
                ko_persistOrders()
            }
        }
        */
        ko_performOrdersLocked {
            ko_applyOrderMutation { list in
                ko_removeFirstMatch(from: list, key: "orderNo", value: orderNo)
            }
        }
    }

    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void)) {
        /* 原实现保留：
        ko_ensureLogEntry(for: key)
        var map = ko_logData[key]!
        let currentTm = Int(Date().timeIntervalSince1970 * 1000)
        ko_advanceLogTimestamp(map: &map, currentTm: currentTm)
        action(&map)
        ko_stringifyLogResult(&map)
        ko_logData[key] = map
        ko_emitLogLine(for: map)
        */
        ko_ensureLogEntry(for: key)
        var map = ko_logData[key]!
        let ts = Int(Date().timeIntervalSince1970 * 1000)
        ko_advanceLogTimestamp(map: &map, currentTm: ts)
        action(&map)
        ko_stringifyLogResult(&map)
        ko_logData[key] = map
        ko_emitLogLine(for: map)
    }
}

private extension KoOrderRepository {

    static func ko_loadOrdersFromDefaults() -> [[String: Any]] {
        guard let ordersArray = UserDefaults.standard.array(forKey: "orders") as? [[String: Any]] else {
            return []
        }
        return ordersArray
    }

    func ko_performOrdersLocked<T>(_ work: () -> T) -> T {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return work()
    }

    func ko_persistOrders() {
        UserDefaults.standard.set(ko_orders, forKey: "orders")
    }

    /// 对订单列表应用变换，若结果与原列表不同则持久化
    func ko_applyOrderMutation(_ transform: ([[String: Any]]) -> [[String: Any]]) {
        let result = transform(ko_orders)
        guard result.count != ko_orders.count else { return }
        ko_orders = result
        ko_persistOrders()
    }

    /// 移除列表中指定 key/value 匹配的第一条记录
    func ko_removeFirstMatch(from list: [[String: Any]], key: String, value: String) -> [[String: Any]] {
        var found = false
        return list.filter { item in
            guard !found else { return true }
            if ((item[key] as? String) ?? "") == value {
                found = true
                return false
            }
            return true
        }
    }

    func ko_ensureLogEntry(for key: String) {
        /* 原实现保留：
        if ko_logData.keys.contains(key) { return }
        var map: [String: Any] = [:]
        map["event"] = ""
        ...逐字段赋值...
        ko_logData[key] = map
        */
        guard !ko_logData.keys.contains(key) else { return }
        let defaults: [String: Any] = [
            "event": "", "resultCode": 0,
            "result": "", // 结果内容，尽量具体
            "code": "", // 商品的productId
            "orderId": "", "durationTime": 0,
            "elapsedTime": 0, "uuid": key,
            "tm": 0, "sec_id": 0
        ]
        ko_logData[key] = defaults
    }

    func ko_advanceLogTimestamp(map: inout [String: Any], currentTm: Int) {
        /* 原实现保留：
        let lastTm = map["tm"] as! Int
        if lastTm == 0 {
            map["elapsedTime"] = 0; map["tm"] = currentTm; map["sec_id"] = 0
        } else {
            map["elapsedTime"] = currentTm - lastTm; map["tm"] = currentTm
            map["sec_id"] = (map["sec_id"] as! Int) + 1
        }
        */
        let lastTm = map["tm"] as! Int
        let isInitial = lastTm == 0
        map["elapsedTime"] = isInitial ? 0 : (currentTm - lastTm)
        map["tm"] = currentTm
        map["sec_id"] = isInitial ? 0 : (map["sec_id"] as! Int) + 1
    }

    func ko_stringifyLogResult(_ map: inout [String: Any]) {
        /* 原实现保留：
        if let result = map["result"] as? [String: Any] {
            let joined = result.map { $0 + ": " + String(describing: $1) }.joined(separator: ", ")
            map["result"] = joined
        }
        */
        guard let result = map["result"] as? [String: Any] else { return }
        map["result"] = result.reduce(into: [String]()) { acc, pair in
            acc.append(pair.key + ": " + String(describing: pair.value))
        }.joined(separator: ", ")
    }

    func ko_emitLogLine(for map: [String: Any]) {
        /* 原实现保留：
        if let jsonData = try? JSONSerialization.data(withJSONObject: map, options: [.fragmentsAllowed]),
           let jsonStr = String(data: jsonData, encoding: .utf8) {
            ko_addLog?(jsonStr)
        }
        */
        let jsonStr = (try? JSONSerialization.data(withJSONObject: map, options: [.fragmentsAllowed]))
            .flatMap { String(data: $0, encoding: .utf8) }
        jsonStr.map { ko_addLog?($0) }
    }
}
