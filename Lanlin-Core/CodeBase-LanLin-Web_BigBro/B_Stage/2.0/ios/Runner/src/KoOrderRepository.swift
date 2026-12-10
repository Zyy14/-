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
        var updatedOrders = ko_orders
        updatedOrders.append(order)
        ko_orders = updatedOrders
        ko_ordersLock.unlock()
        ko_saveOrders()
    }
    
    /// 根据商品代码获取订单
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
                
        ko_ordersLock.lock()
        var foundOrder: [String: Any]? = nil
        for orderItem in ko_orders {
            if let code = orderItem["goodsCode"] as? String, code == goodsCode {
                foundOrder = orderItem
                break
            }
        }
        ko_ordersLock.unlock()
        return foundOrder
    }
    
    /// 根据商品代码获取最后一个订单
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
                
        ko_ordersLock.lock()
        var targetOrder: [String: Any]? = nil
        let reversedOrders = ko_orders.reversed()
        for item in reversedOrders {
            guard let code = item["goodsCode"] as? String else { continue }
            if code == goodsCode {
                targetOrder = item
                break
            }
        }
        ko_ordersLock.unlock()
        return targetOrder
    }
    
    /// 根据订单号获取订单
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
                
        ko_ordersLock.lock()
        let matchedOrders = ko_orders.compactMap { order -> [String: Any]? in
            guard let no = order["orderNo"] as? String, no == orderNo else { return nil }
            return order
        }
        ko_ordersLock.unlock()
        return matchedOrders.first
    }
    
    /// 根据商品代码删除订单
    func ko_removeOrder(byGoodsCode goodsCode: String) {
                
        ko_ordersLock.lock()
        let beforeCount = ko_orders.count
        let remaining = ko_orders.filter { order in
            let code = order["goodsCode"] as? String
            return code != goodsCode
        }
        ko_orders = remaining
        let afterCount = ko_orders.count
        ko_ordersLock.unlock()
        
        if beforeCount != afterCount {
            ko_saveOrders()
        }
    }
    
    /// 根据订单号删除订单
    func ko_removeOrder(byOrderNo orderNo: String) {
                
        ko_ordersLock.lock()
        let sizeBefore = ko_orders.count
        ko_orders = ko_orders.compactMap { order in
            guard let no = order["orderNo"] as? String else { return order }
            return no == orderNo ? nil : order
        }
        let sizeAfter = ko_orders.count
        ko_ordersLock.unlock()
        
        let hasChanged = sizeBefore > sizeAfter
        if hasChanged {
            ko_saveOrders()
        }
    }
    
    /// 保存订单到持久化存储
    private func ko_saveOrders() {
                
        let defaults = UserDefaults.standard
        let key = "orders"
        let data = ko_orders
        defaults.set(data, forKey: key)
        defaults.synchronize()
    }
    
    /// 从持久化存储加载订单
    private func ko_loadOrders() -> [[String: Any]] {
                
        let storage = UserDefaults.standard
        let storageKey = "orders"
        let retrievedData = storage.array(forKey: storageKey)
        
        if let typedArray = retrievedData as? [[String: Any]] {
            return typedArray
        }
        
        return []
    }
    
    private func ko_createLog(key: String) {
                
        let existingKeys = ko_logData.keys
        guard !existingKeys.contains(key) else {
            return
        }
        
        let defaultStringValue = ""
        let defaultIntValue = 0
        
        var logMap: [String: Any] = [:]
        logMap["event"] = defaultStringValue
        logMap["resultCode"] = defaultIntValue
        logMap["result"] = defaultStringValue
        logMap["code"] = defaultStringValue
        logMap["orderId"] = defaultStringValue
        logMap["durationTime"] = defaultIntValue
        logMap["elapsedTime"] = defaultIntValue
        logMap["uuid"] = key
        logMap["tm"] = defaultIntValue
        logMap["sec_id"] = defaultIntValue
        
        ko_logData[key] = logMap
    }
    
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void )) {
                
        ko_createLog(key: key)
        
        guard var logMap = ko_logData[key] else { return }
        
        let now = Date()
        let timestampMillis = Int(now.timeIntervalSince1970 * 1000.0)
        let previousTimestamp = logMap["tm"] as! Int
        let isFirstLog = (previousTimestamp == 0)
        
        if isFirstLog {
            logMap["elapsedTime"] = 0
            logMap["tm"] = timestampMillis
            logMap["sec_id"] = 0
        } else {
            let elapsed = timestampMillis - previousTimestamp
            let currentSecId = logMap["sec_id"] as! Int
            let nextSecId = currentSecId + 1
            
            logMap["elapsedTime"] = elapsed
            logMap["tm"] = timestampMillis
            logMap["sec_id"] = nextSecId
        }
        
        action(&logMap)
        
        if let resultDict = logMap["result"] as? [String: Any] {
            let pairs = resultDict.map { key, value in
                return key + ": " + String(describing: value)
            }
            let combinedString = pairs.joined(separator: ", ")
            logMap["result"] = combinedString
        }
        
        ko_logData[key] = logMap
        
        guard let serialized = try? JSONSerialization.data(withJSONObject: logMap, options: [.fragmentsAllowed]) else {
            return
        }
        
        guard let jsonString = String(data: serialized, encoding: .utf8) else {
            return
        }
        
        ko_addLog?(jsonString)
    }
}
