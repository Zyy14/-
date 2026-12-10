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
    
    /// 添加订单
    func ko_addOrder(_ order: [String: Any]) {
        ko_ordersLock.lock()
        ko_orders.append(order)
        ko_commitOrderChanges()
        ko_ordersLock.unlock()
    }
    
    /// Commit order changes to persistent storage
    private func ko_commitOrderChanges() {
        UserDefaults.standard.set(ko_orders, forKey: "orders")
    }
    
    /// 根据商品代码获取订单
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_ordersLock.lock()
        let matchedIndex = ko_findFirstOrderIndex(fieldName: "goodsCode", matchValue: goodsCode)
        if matchedIndex != nil {
            ko_ensureOrderHasUUID(atIndex: matchedIndex!)
            let order = ko_orders[matchedIndex!]
            ko_ordersLock.unlock()
            return order
        }
        ko_ordersLock.unlock()
        return nil
    }
    
    /// 根据商品代码获取最后一个订单
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_ordersLock.lock()
        let matchedIndex = ko_findLastOrderIndex(fieldName: "goodsCode", matchValue: goodsCode)
        if matchedIndex != nil {
            ko_ensureOrderHasUUID(atIndex: matchedIndex!)
            let order = ko_orders[matchedIndex!]
            ko_ordersLock.unlock()
            return order
        }
        ko_ordersLock.unlock()
        return nil
    }
    
    /// 根据订单号获取订单
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_ordersLock.lock()
        let matchedIndex = ko_findFirstOrderIndex(fieldName: "orderNo", matchValue: orderNo)
        if matchedIndex != nil {
            ko_ensureOrderHasUUID(atIndex: matchedIndex!)
            let order = ko_orders[matchedIndex!]
            ko_ordersLock.unlock()
            return order
        }
        ko_ordersLock.unlock()
        return nil
    }
    
    /// Ensure order has UUID at given index
    private func ko_ensureOrderHasUUID(atIndex index: Int) {
        let order = ko_orders[index]
        let existingUUID = order["logUUid"] as? String
        
        if existingUUID == nil || existingUUID!.isEmpty {
            let newUUID = UUID().uuidString
            ko_orders[index]["logUUid"] = newUUID
            ko_commitOrderChanges()
        }
    }
    
    /// Find first order index by field
    private func ko_findFirstOrderIndex(fieldName: String, matchValue: String) -> Int? {
        var currentPosition = 0
        for orderItem in ko_orders {
            let extractedValue = (orderItem[fieldName] as? String) ?? ""
            if extractedValue == matchValue {
                return currentPosition
            }
            currentPosition = currentPosition + 1
        }
        return nil
    }
    
    /// Find last order index by field
    private func ko_findLastOrderIndex(fieldName: String, matchValue: String) -> Int? {
        var lastMatchIndex: Int? = nil
        var currentPosition = 0
        for orderItem in ko_orders {
            let extractedValue = (orderItem[fieldName] as? String) ?? ""
            if extractedValue == matchValue {
                lastMatchIndex = currentPosition
            }
            currentPosition = currentPosition + 1
        }
        return lastMatchIndex
    }
    
    /// 根据商品代码删除订单
    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_ordersLock.lock()
        let targetIndex = ko_findOrderIndex(fieldName: "goodsCode", matchValue: goodsCode)
        if targetIndex != nil {
            ko_orders.remove(at: targetIndex!)
            ko_commitOrderChanges()
        }
        ko_ordersLock.unlock()
    }
    
    /// 根据订单号删除订单
    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_ordersLock.lock()
        let targetIndex = ko_findOrderIndex(fieldName: "orderNo", matchValue: orderNo)
        if targetIndex != nil {
            ko_orders.remove(at: targetIndex!)
            ko_commitOrderChanges()
        }
        ko_ordersLock.unlock()
    }
    
    /// Find order index by field
    private func ko_findOrderIndex(fieldName: String, matchValue: String) -> Int? {
        var currentPosition = 0
        for orderItem in ko_orders {
            let extractedValue = (orderItem[fieldName] as? String) ?? ""
            if extractedValue == matchValue {
                return currentPosition
            }
            currentPosition = currentPosition + 1
        }
        return nil
    }
    
    /// 保存订单到持久化存储
    private func ko_saveOrders() {
        ko_commitOrderChanges()
    }
    
    /// 从持久化存储加载订单
    private func ko_loadOrders() -> [[String: Any]] {
        let storageKey = "orders"
        let rawData = UserDefaults.standard.array(forKey: storageKey)
        
        if rawData == nil {
            return []
        }
        
        let typedArray = ko_convertToTypedOrderArray(rawData: rawData!)
        return typedArray
    }
    
    /// Convert to typed order array
    private func ko_convertToTypedOrderArray(rawData: Any) -> [[String: Any]] {
        if let validOrderArray = rawData as? [[String: Any]] {
            return validOrderArray
        }
        return []
    }
    
    
    private func ko_createLog(key: String) {
        let allKeys = ko_logData.keys
        if allKeys.contains(key) {
            return
        }
        
        let initializedLog = ko_constructInitialLogStructure(identifier: key)
        ko_logData[key] = initializedLog
    }
    
    /// Construct initial log structure
    private func ko_constructInitialLogStructure(identifier: String) -> [String: Any] {
        var logData: [String: Any] = [:]
        logData["event"] = ""
        logData["resultCode"] = 0
        logData["result"] = ""
        logData["code"] = ""
        logData["orderId"] = ""
        logData["durationTime"] = 0
        logData["elapsedTime"] = 0
        logData["uuid"] = identifier
        logData["tm"] = 0
        logData["sec_id"] = 0
        return logData
    }
    
    
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void )) {
        ko_createLog(key: key)
        
        var logEntry = ko_logData[key]!
        let timestampMetrics = ko_computeTimestampMetrics(existingLog: logEntry)
        logEntry = ko_applyTimestampUpdates(logEntry: logEntry, metrics: timestampMetrics)
        
        action(&logEntry)
        
        logEntry = ko_transformResultField(logEntry: logEntry)
        ko_logData[key] = logEntry
        ko_dispatchLogOutput(logEntry: logEntry)
    }
    
    /// Compute timestamp metrics
    private func ko_computeTimestampMetrics(existingLog: [String: Any]) -> (currentTime: Int, elapsed: Int, nextSecId: Int) {
        let nowMillis = Int(Date().timeIntervalSince1970 * 1000)
        let lastTimestamp = existingLog["tm"] as! Int
        
        if lastTimestamp == 0 {
            return (currentTime: nowMillis, elapsed: 0, nextSecId: 0)
        } else {
            let timeDifference = nowMillis - lastTimestamp
            let currentSecId = existingLog["sec_id"] as! Int
            let nextSecId = currentSecId + 1
            return (currentTime: nowMillis, elapsed: timeDifference, nextSecId: nextSecId)
        }
    }
    
    /// Apply timestamp updates
    private func ko_applyTimestampUpdates(logEntry: [String: Any], metrics: (currentTime: Int, elapsed: Int, nextSecId: Int)) -> [String: Any] {
        var modifiedLog = logEntry
        modifiedLog["elapsedTime"] = metrics.elapsed
        modifiedLog["tm"] = metrics.currentTime
        modifiedLog["sec_id"] = metrics.nextSecId
        return modifiedLog
    }
    
    /// Transform result field
    private func ko_transformResultField(logEntry: [String: Any]) -> [String: Any] {
        var transformedLog = logEntry
        
        if let resultDictionary = logEntry["result"] as? [String: Any] {
            let serializedString = ko_serializeResultDictionary(dict: resultDictionary)
            transformedLog["result"] = serializedString
        }
        
        return transformedLog
    }
    
    /// Serialize result dictionary
    private func ko_serializeResultDictionary(dict: [String: Any]) -> String {
        let stringPairs = dict.map { pair in
            return String(format: "%@: %@", pair.key, String(describing: pair.value))
        }
        return stringPairs.joined(separator: ", ")
    }
    
    /// Dispatch log output
    private func ko_dispatchLogOutput(logEntry: [String: Any]) {
        let jsonAttempt = try? JSONSerialization.data(withJSONObject: logEntry, options: [.fragmentsAllowed])
        
        if jsonAttempt == nil {
            return
        }
        
        let jsonString = String(data: jsonAttempt!, encoding: .utf8)
        if jsonString != nil {
            ko_addLog?(jsonString!)
        }
    }
}
