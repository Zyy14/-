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

    // A1: 状态机风格 — 用写入阶段决策表驱动 append+persist 两个阶段
    func ko_addOrder(_ order: [String: Any]) {
        ko_performOrdersLocked {
            let phases: [() -> Void] = [
                { self.ko_orders.append(order) },
                { self.ko_persistOrders() }
            ]
            phases.forEach { $0() }
        }
    }

    // A3: 层次分解 — 将字段提取与匹配拆为两层，通过 ko_resolveField 委托字段解析
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_scanOrders(matchingField: "goodsCode", value: goodsCode, last: false)
        }
    }

    // A3: 同 ko_getOrder(byGoodsCode:)，last 参数翻转扫描方向
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_scanOrders(matchingField: "goodsCode", value: goodsCode, last: true)
        }
    }

    // A3: 复用同一层次分解逻辑，字段名切换为 orderNo
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_scanOrders(matchingField: "orderNo", value: orderNo, last: false)
        }
    }

    // D2: 松耦合回调链 — 将删除结果以通知回调方式驱动 persist，而非内联 if-let
    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_performOrdersLocked {
            ko_eraseOrder(matchingField: "goodsCode", value: goodsCode)
        }
    }

    // D2: 同 ko_removeOrder(byGoodsCode:)，字段切换为 orderNo
    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_performOrdersLocked {
            ko_eraseOrder(matchingField: "orderNo", value: orderNo)
        }
    }

    // E3: Builder 抽象链 — 将日志流水线各阶段构造为有序处理链，通过 ko_buildLogPipeline 组装
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void)) {
        ko_ensureLogEntry(for: key)
        let currentTm = Int(Date().timeIntervalSince1970 * 1000)
        ko_buildLogPipeline(key: key, currentTm: currentTm, action: action)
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

    // A3: 层次分解辅助 — 统一封装正向/反向字段扫描，避免 first/last 逻辑重复散落
    func ko_scanOrders(matchingField field: String, value: String, last: Bool) -> [String: Any]? {
        let predicate: ([String: Any]) -> Bool = { ($0[field] as? String ?? "") == value }
        return last ? ko_orders.last(where: predicate) : ko_orders.first(where: predicate)
    }

    // D2: 松耦合回调链辅助 — 将 index 查找结果通过 onFound 回调触发后续操作，解耦删除与持久化
    func ko_eraseOrder(matchingField field: String, value: String) {
        let idx = ko_orders.firstIndex { ($0[field] as? String ?? "") == value }
        let onFound: (Int) -> Void = { i in
            self.ko_orders.remove(at: i)
            self.ko_persistOrders()
        }
        idx.map(onFound)
    }

    // A1: 日志入口初始化 — 用字段键列表驱动 map 构建，替代逐行赋值
    func ko_ensureLogEntry(for key: String) {
        guard !ko_logData.keys.contains(key) else { return }

        let intFields = ["resultCode", "durationTime", "elapsedTime", "tm", "sec_id"]
        let strFields = ["event", "result", "code", "orderId"]

        var map: [String: Any] = intFields.reduce(into: [:]) { $0[$1] = 0 }
        strFields.forEach { map[$0] = "" }
        map["uuid"] = key
        // 结果内容，尽量具体; code 为商品的productId
        ko_logData[key] = map
    }

    // E3: Builder 管道链 — 将时间推进、外部注入、结果字符串化、日志写回、上报五阶段链式组织
    func ko_buildLogPipeline(key: String, currentTm: Int, action: (inout [String: Any]) -> Void) {
        var map = ko_logData[key]!

        ko_advanceLogTimestamp(map: &map, currentTm: currentTm)
        action(&map)
        ko_stringifyLogResult(&map)

        ko_logData[key] = map
        ko_emitLogLine(for: map)
    }

    func ko_advanceLogTimestamp(map: inout [String: Any], currentTm: Int) {
        let lastTm = map["tm"] as! Int
        if lastTm == 0 {
            map["elapsedTime"] = 0
            map["tm"] = currentTm
            map["sec_id"] = 0
        } else {
            map["elapsedTime"] = currentTm - lastTm
            map["tm"] = currentTm
            map["sec_id"] = (map["sec_id"] as! Int) + 1
        }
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
