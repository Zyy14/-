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
        ko_orders = ko_loadOrders()
    }
    
    /// 执行带锁的操作
    private func ko_performLockedOperation<T>(_ operation: () -> T) -> T {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return operation()
    }
    
    /// 查找订单索引
    private func ko_findOrderIndex(matching predicate: ([String: Any]) -> Bool) -> Int? {
        for idx in ko_orders.indices {
            if predicate(ko_orders[idx]) {
                return idx
            }
        }
        return nil
    }
    
    /// 构建日志条目
    private func ko_buildLogEntry(uuid: String) -> [String: Any] {
        var entry: [String: Any] = [:]
        entry["event"] = ""
        entry["resultCode"] = 0
        entry["result"] = "" // 结果内容，尽量具体
        entry["code"] = "" // 商品的productId
        entry["orderId"] = ""
        entry["durationTime"] = 0
        entry["elapsedTime"] = 0
        entry["uuid"] = uuid
        entry["tm"] = 0
        entry["sec_id"] = 0
        return entry
    }
    
    /// 转换结果字典为字符串
    private func ko_transformResultIfNeeded(map: inout [String: Any]) {
        guard let resultDict = map["result"] as? [String: Any] else { return }
        var parts: [String] = []
        resultDict.forEach { (k, v) in
            let segment = k + ": " + String(describing: v)
            parts.append(segment)
        }
        map["result"] = parts.joined(separator: ", ")
    }
    
    /// 输出日志JSON
    private func ko_emitLogJson(map: [String: Any]) {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: map, options: [.fragmentsAllowed]) else { return }
        guard let jsonStr = String(data: jsonData, encoding: .utf8) else { return }
        ko_addLog?(jsonStr)
    }
    
    /// 添加订单
    func ko_addOrder(_ order: [String: Any]) {
        
        ko_performLockedOperation {
            var mutableOrders = ko_orders
            mutableOrders.append(order)
            ko_orders = mutableOrders
            ko_saveOrders()
        }
    }
    
    /// 根据商品代码获取订单
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        
        return ko_performLockedOperation {
            let filtered = ko_orders.filter { order in
                let code = (order["goodsCode"] as? String) ?? ""
                return code == goodsCode
            }
            guard filtered.isEmpty == false else { return nil }
            return filtered[0]
        }
    }
    
    /// 根据商品代码获取最后一个订单
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        
        return ko_performLockedOperation {
            var matchedOrder: [String: Any]? = nil
            ko_orders.forEach { order in
                let code = (order["goodsCode"] as? String) ?? ""
                if code == goodsCode {
                    matchedOrder = order
                }
            }
            return matchedOrder
        }
    }
    
    /// 根据订单号获取订单
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        
        return ko_performLockedOperation {
            let matchingIndex = ko_findOrderIndex { order in
                let no = (order["orderNo"] as? String) ?? ""
                return no == orderNo
            }
            guard let idx = matchingIndex else { return nil }
            return ko_orders[idx]
        }
    }
    
    /// 根据商品代码删除订单
    func ko_removeOrder(byGoodsCode goodsCode: String) {
        
        ko_performLockedOperation {
            let predicate: ([String: Any]) -> Bool = { order in
                let code = (order["goodsCode"] as? String) ?? ""
                return code == goodsCode
            }
            guard let targetIndex = ko_findOrderIndex(matching: predicate) else { return }
            var updatedOrders = ko_orders
            updatedOrders.remove(at: targetIndex)
            ko_orders = updatedOrders
            ko_saveOrders()
        }
    }
    
    /// 根据订单号删除订单
    func ko_removeOrder(byOrderNo orderNo: String) {
        
        ko_performLockedOperation {
            var removalIndex: Int? = nil
            for (idx, order) in ko_orders.enumerated() {
                let no = (order["orderNo"] as? String) ?? ""
                if no == orderNo {
                    removalIndex = idx
                    break
                }
            }
            if let idx = removalIndex {
                ko_orders.remove(at: idx)
                ko_saveOrders()
            }
        }
    }
    
    /// 保存订单到持久化存储
    private func ko_saveOrders() {
        UserDefaults.standard.set(ko_orders, forKey: "orders")
    }
    
    /// 从持久化存储加载订单
    private func ko_loadOrders() -> [[String: Any]] {
        
        let stored = UserDefaults.standard.object(forKey: "orders")
        let asArray = stored as? [[String: Any]]
        let result = asArray ?? []
        return result
    }
    
    private func ko_createLog(key: String) {
        
        let existsAlready = ko_logData[key] != nil
        if existsAlready { return }
        ko_logData[key] = ko_buildLogEntry(uuid: key)
    }
    
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void )) {
        
        ko_createLog(key: key)
        
        var map = ko_logData[key]!
        let nowMs = Int(Date().timeIntervalSince1970 * 1000)
        let prevTm = map["tm"] as! Int
        
        let isFirstStep = prevTm == 0
        let computedElapsed: Int
        let computedSecId: Int
        if isFirstStep {
            computedElapsed = 0
            computedSecId = 0
        } else {
            computedElapsed = nowMs - prevTm
            computedSecId = (map["sec_id"] as! Int) + 1
        }
        
        map["elapsedTime"] = computedElapsed
        map["tm"] = nowMs
        map["sec_id"] = computedSecId
        
        action(&map)
        
        ko_transformResultIfNeeded(map: &map)
        ko_logData[key] = map
        ko_emitLogJson(map: map)
    }
}
