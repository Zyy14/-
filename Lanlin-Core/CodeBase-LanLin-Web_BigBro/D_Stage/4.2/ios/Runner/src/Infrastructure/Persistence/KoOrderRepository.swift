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
        ko_orders = ko_defaultsOrderSnapshot()
    }

    func ko_addOrder(_ order: [String: Any]) {
        ko_performOrdersLocked {
            ko_mutateOrders(with: KoOrderCommand(field: nil, value: nil, insertion: order))
        }
    }

    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        return ko_performOrdersLocked {
            ko_queryOrders(field: "goodsCode", value: goodsCode, strategy: .first)
        }
    }

    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        return ko_performOrdersLocked {
            ko_queryOrders(field: "goodsCode", value: goodsCode, strategy: .last)
        }
    }

    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        return ko_performOrdersLocked {
            ko_queryOrders(field: "orderNo", value: orderNo, strategy: .first)
        }
    }

    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_performOrdersLocked {
            ko_mutateOrders(with: KoOrderCommand(field: "goodsCode", value: goodsCode, insertion: nil))
        }
    }

    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_performOrdersLocked {
            ko_mutateOrders(with: KoOrderCommand(field: "orderNo", value: orderNo, insertion: nil))
        }
    }

    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void)) {
        ko_ensureLogEntry(for: key)
        var ctx = KoLogContext(map: ko_logData[key]!, tm: Int(Date().timeIntervalSince1970 * 1000))
        ctx.ko_advance()
        action(&ctx.map)
        ctx.ko_flatten()
        ko_logData[key] = ctx.map
        ko_emitLogLine(for: ctx.map)
    }
}

// MARK: - 订单操作指令

private struct KoOrderCommand {
    let field: String?
    let value: String?
    let insertion: [String: Any]?
}

// MARK: - 日志步骤上下文

private struct KoLogContext {
    var map: [String: Any]
    let tm: Int

    mutating func ko_advance() {
        let lastTm = map["tm"] as! Int
        map["tm"] = tm
        if lastTm == 0 {
            map["elapsedTime"] = 0
            map["sec_id"] = 0
        } else {
            map["elapsedTime"] = tm - lastTm
            map["sec_id"] = (map["sec_id"] as! Int) + 1
        }
    }

    mutating func ko_flatten() {
        guard let result = map["result"] as? [String: Any] else { return }
        let joined = result.map { $0 + ": " + String(describing: $1) }.joined(separator: ", ")
        map["result"] = joined
    }
}

// MARK: - 查询策略

private extension KoOrderRepository {

    struct KoQueryStrategy {
        let pick: ([[String: Any]], (([String: Any]) -> Bool)) -> [String: Any]?
        static let first = KoQueryStrategy { arr, pred in arr.first(where: pred) }
        static let last  = KoQueryStrategy { arr, pred in arr.last(where: pred) }
    }

    func ko_queryOrders(field: String, value: String, strategy: KoQueryStrategy) -> [String: Any]? {
        strategy.pick(ko_orders) { ($0[field] as? String) ?? "" == value }
    }

    func ko_mutateOrders(with command: KoOrderCommand) {
        if let order = command.insertion {
            ko_orders.append(order)
            ko_syncOrdersToDefaults()
            return
        }
        guard let field = command.field, let value = command.value else { return }
        guard let idx = ko_orders.firstIndex(where: { ($0[field] as? String) ?? "" == value }) else { return }
        ko_orders.remove(at: idx)
        ko_syncOrdersToDefaults()
    }
}

private extension KoOrderRepository {

    func ko_defaultsOrderSnapshot() -> [[String: Any]] {
        return (UserDefaults.standard.array(forKey: "orders") as? [[String: Any]]) ?? []
    }

    func ko_performOrdersLocked<T>(_ work: () -> T) -> T {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return work()
    }

    func ko_syncOrdersToDefaults() {
        UserDefaults.standard.set(ko_orders, forKey: "orders")
    }

    func ko_ensureLogEntry(for key: String) {
        guard !ko_logData.keys.contains(key) else { return }
        ko_logData[key] = ko_buildInitialLogEntry(uuid: key)
    }

    func ko_buildInitialLogEntry(uuid: String) -> [String: Any] {
        let fields: [(String, Any)] = [
            ("event", ""), ("resultCode", 0),
            ("result", ""), // 结果内容，尽量具体
            ("code", ""), // 商品的productId
            ("orderId", ""), ("durationTime", 0),
            ("elapsedTime", 0), ("uuid", uuid),
            ("tm", 0), ("sec_id", 0)
        ]
        return fields.reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
    }

    func ko_emitLogLine(for map: [String: Any]) {
        if let jsonData = try? JSONSerialization.data(withJSONObject: map, options: [.fragmentsAllowed]),
           let jsonStr = String(data: jsonData, encoding: .utf8) {
            ko_addLog?(jsonStr)
        }
    }
}
