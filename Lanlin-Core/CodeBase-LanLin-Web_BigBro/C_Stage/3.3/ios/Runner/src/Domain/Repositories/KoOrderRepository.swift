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
    
    private lazy var ko_logTemplate: [String: Any] = {
        var seed: [String: Any] = [:]
        let textFields = ["event", "result", "code", "orderId"]
        textFields.forEach { seed[$0] = "" }
        let numFields = ["resultCode", "durationTime", "elapsedTime", "tm", "sec_id"]
        numFields.forEach { seed[$0] = 0 }
        return seed
    }()
    
    var ko_addLog: ((String) -> Void)?
    
    public init() {
        ko_orders = ko_loadOrders()
    }
    
    /// 添加订单
    func ko_addOrder(_ order: [String: Any]) {
        ko_mutateOrders { list in
            list.append(order)
        }
    }
    
    /// 根据商品代码获取订单
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        return ko_locateOrder(field: "goodsCode", value: goodsCode, fromEnd: false)
    }
    
    /// 根据商品代码获取最后一个订单
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        return ko_locateOrder(field: "goodsCode", value: goodsCode, fromEnd: true)
    }
    
    /// 根据订单号获取订单
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        return ko_locateOrder(field: "orderNo", value: orderNo, fromEnd: false)
    }
    
    /// 根据商品代码删除订单
    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_eraseOrder(field: "goodsCode", value: goodsCode)
    }
    
    /// 根据订单号删除订单
    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_eraseOrder(field: "orderNo", value: orderNo)
    }
    
    /// 保存订单到持久化存储
    private func ko_saveOrders() {
        UserDefaults.standard.set(ko_orders, forKey: "orders")
    }
    
    /// 从持久化存储加载订单
    private func ko_loadOrders() -> [[String: Any]] {
        let raw = UserDefaults.standard.object(forKey: "orders")
        guard raw != nil else { return [] }
        guard let typed = raw as? [[String: Any]] else { return [] }
        return typed
    }
    
    private func ko_createLog(key: String) {
        guard ko_logData[key] == nil else { return }
        var blueprint = ko_logTemplate
        blueprint["uuid"] = key
        ko_logData[key] = blueprint
    }
    
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void )) {
        ko_createLog(key: key)
        
        var map = ko_logData[key]!
        let nowMs = Int(Date().timeIntervalSince1970 * 1000)
        ko_advanceTimeline(map: &map, nowMs: nowMs)
        action(&map)
        ko_normalizeResultField(map: &map)
        ko_logData[key] = map
        ko_emitLogEntry(map: map)
    }
    
    /// 在锁保护下变更订单列表并持久化
    private func ko_mutateOrders(block: (inout [[String: Any]]) -> Void) {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        block(&ko_orders)
        ko_saveOrders()
    }
    
    /// 按字段名和值定位订单
    private func ko_locateOrder(field: String, value: String, fromEnd: Bool) -> [String: Any]? {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        let source: [[String: Any]] = fromEnd ? ko_orders.reversed() : ko_orders
        var idx = 0
        while idx < source.count {
            let entry = source[idx]
            let stored = (entry[field] as? String) ?? ""
            if stored == value {
                return entry
            }
            idx += 1
        }
        return nil
    }
    
    /// 按字段名和值擦除首个匹配订单
    private func ko_eraseOrder(field: String, value: String) {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        var cursor = 0
        var found = false
        while cursor < ko_orders.count {
            let stored = (ko_orders[cursor][field] as? String) ?? ""
            if stored == value {
                found = true
                break
            }
            cursor += 1
        }
        guard found else { return }
        ko_orders.remove(at: cursor)
        ko_saveOrders()
    }
    
    /// 推进日志时间线
    private func ko_advanceTimeline(map: inout [String: Any], nowMs: Int) {
        let lastTm = map["tm"] as! Int
        let isFirst = (lastTm == 0)
        map["tm"] = nowMs
        map["elapsedTime"] = isFirst ? 0 : (nowMs - lastTm)
        map["sec_id"] = isFirst ? 0 : ((map["sec_id"] as! Int) + 1)
    }
    
    /// 将result字段中的字典转为可读字符串
    private func ko_normalizeResultField(map: inout [String: Any]) {
        guard let dictResult = map["result"] as? [String: Any] else { return }
        let pieces = dictResult.map { pair -> String in
            return pair.key + ": " + String(describing: pair.value)
        }
        map["result"] = pieces.joined(separator: ", ")
    }
    
    /// 序列化并发送日志
    private func ko_emitLogEntry(map: [String: Any]) {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: map, options: [.fragmentsAllowed]) else { return }
        guard let text = String(data: jsonData, encoding: .utf8) else { return }
        ko_addLog?(text)
    }
}
