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
class KoOrderRepository {
    
    static let shared = KoOrderRepository()
    
    private var ko_orders: [[String: Any]] = []
    private let ko_ordersLock = NSLock()
    private var ko_logData: [String: [String: Any]] = [:]
    
    var ko_addLog: ((String) -> Void)?
    
    private init() {
        ko_orders = ko_loadOrders()
    }
    
    /// 添加订单
    func ko_addOrder(_ order: [String: Any]) {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        ko_orders.append(order)
        ko_saveOrders()
    }
    
    /// 根据商品代码获取订单
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        return ko_orders.first { (($0["goodsCode"] as? String) ?? "") == goodsCode }
    }
    
    /// 根据商品代码获取最后一个订单
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        return ko_orders.last { (($0["goodsCode"] as? String) ?? "") == goodsCode }
    }
    
    /// 根据订单号获取订单
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        return ko_orders.first { (($0["orderNo"] as? String) ?? "") == orderNo }
    }
    
    /// 根据商品代码删除订单
    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        if let index = ko_orders.firstIndex(where: { (($0["goodsCode"] as? String) ?? "") == goodsCode }) {
            ko_orders.remove(at: index)
            ko_saveOrders()
        }
    }
    
    /// 根据订单号删除订单
    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        if let index = ko_orders.firstIndex(where: { (($0["orderNo"] as? String) ?? "") == orderNo }) {
            ko_orders.remove(at: index)
            ko_saveOrders()
        }
    }
    
    /// 保存订单到持久化存储
    private func ko_saveOrders() {
        UserDefaults.standard.set(ko_orders, forKey: "orders")
    }
    
    /// 从持久化存储加载订单
    private func ko_loadOrders() -> [[String: Any]] {
        guard let ordersArray = UserDefaults.standard.array(forKey: "orders") as? [[String: Any]] else {
            return []
        }
        
        return ordersArray
    }
    
    private func ko_createLog(key: String) {
        if ko_logData.keys.contains(key) {
            return
        }
        var map: [String: Any] = [:]
        map["event"] = ""
        map["resultCode"] = 0
        map["result"] = "" // 结果内容，尽量具体
        map["code"] = "" // 商品的productId
        map["orderId"] = ""
        map["durationTime"] = 0
        map["elapsedTime"] = 0
        map["uuid"] = key
        map["tm"] = 0
        map["sec_id"] = 0
        ko_logData[key] = map
    }
    
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void )) {
        ko_createLog(key: key)
        
        var map = ko_logData[key]!
        let currentTm = Int(Date().timeIntervalSince1970 * 1000)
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
        action(&map)
        if let result = map["result"] as? [String: Any] {
            let joined = result.map { $0 + ": " + String(describing: $1) }.joined(separator: ", ")
            map["result"] = joined
        }
        ko_logData[key] = map
        
        if let jsonData = try? JSONSerialization.data(withJSONObject: map, options: [.fragmentsAllowed]),
           let jsonStr = String(data: jsonData, encoding: .utf8) {
            ko_addLog?(jsonStr)
        }

    }
}
