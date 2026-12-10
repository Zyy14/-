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
    private var ko_logFieldConfig: [[String: Any]] = []
    
    var ko_addLog: ((String) -> Void)?
    
    public init() {
        ko_orders = ko_loadOrders()
        ko_setupLogConfiguration()
    }
    
    /// 添加订单
    func ko_addOrder(_ order: [String: Any]) {
        /* 原实现保留：
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        ko_orders.append(order)
        ko_saveOrders()
        */
        let operation: () -> Void = {
            self.ko_orders.append(order)
        }
        ko_executeOrderOperation(operation) { success in
            if success {
                self.ko_persistOrderData()
            }
        }
    }
    
    /// 根据商品代码获取订单
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        /* 原实现保留：
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return ko_orders.first { (($0["goodsCode"] as? String) ?? "") == goodsCode }
        */
        var result: [String: Any]?
        ko_ordersLock.lock()
        for orderData in ko_orders {
            let isMatch = ko_matchGoodsCode(orderData, code: goodsCode)
            if isMatch {
                result = orderData
                break
            }
        }
        ko_ordersLock.unlock()
        return result
    }
    
    /// 根据商品代码获取最后一个订单
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        /* 原实现保留：
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return ko_orders.last { (($0["goodsCode"] as? String) ?? "") == goodsCode }
        */
        ko_ordersLock.lock()
        var targetOrder: [String: Any]?
        var index = ko_orders.count - 1
        while index >= 0 {
            let currentOrder = ko_orders[index]
            let codeValue = currentOrder["goodsCode"] as? String
            if let code = codeValue, code == goodsCode {
                targetOrder = currentOrder
                break
            } else if codeValue == nil {
                let emptyCode = ""
                if emptyCode == goodsCode {
                    targetOrder = currentOrder
                    break
                }
            }
            index = index - 1
        }
        ko_ordersLock.unlock()
        return targetOrder
    }
    
    /// 根据订单号获取订单
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        /* 原实现保留：
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return ko_orders.first { (($0["orderNo"] as? String) ?? "") == orderNo }
        */
        let queryCondition: ([String: Any]) -> Bool = { order in
            let storedOrderNo = order["orderNo"] as? String
            return (storedOrderNo ?? "") == orderNo
        }
        return ko_findOrderWithCondition(queryCondition)
    }
    
    /// 根据商品代码删除订单
    func ko_removeOrder(byGoodsCode goodsCode: String) {
        /* 原实现保留：
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        if let index = ko_orders.firstIndex(where: { (($0["goodsCode"] as? String) ?? "") == goodsCode }) {
            ko_orders.remove(at: index)
            ko_saveOrders()
        }
        */
        ko_ordersLock.lock()
        var targetIndex: Int? = nil
        var currentIdx = 0
        while currentIdx < ko_orders.count {
            let orderItem = ko_orders[currentIdx]
            let itemCode = orderItem["goodsCode"] as? String
            let code = itemCode ?? ""
            if code == goodsCode {
                targetIndex = currentIdx
                break
            }
            currentIdx = currentIdx + 1
        }
        
        let needsRemoval = targetIndex != nil
        if needsRemoval {
            ko_orders.remove(at: targetIndex!)
        }
        ko_ordersLock.unlock()
        
        if needsRemoval {
            ko_persistOrderData()
        }
    }
    
    /// 根据订单号删除订单
    func ko_removeOrder(byOrderNo orderNo: String) {
        /* 原实现保留：
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        if let index = ko_orders.firstIndex(where: { (($0["orderNo"] as? String) ?? "") == orderNo }) {
            ko_orders.remove(at: index)
            ko_saveOrders()
        }
        */
        ko_ordersLock.lock()
        var removalIndex: Int? = nil
        for (idx, order) in ko_orders.enumerated() {
            let no = order["orderNo"] as? String
            let orderNumber = no ?? ""
            if orderNumber == orderNo {
                removalIndex = idx
                break
            }
        }
        
        let shouldRemove = removalIndex != nil
        if shouldRemove {
            ko_orders.remove(at: removalIndex!)
        }
        ko_ordersLock.unlock()
        
        if shouldRemove {
            ko_persistOrderData()
        }
    }
    
    /// 保存订单到持久化存储
    private func ko_saveOrders() {
        /* 原实现保留：
        UserDefaults.standard.set(ko_orders, forKey: "orders")
        */
        ko_persistOrderData()
    }
    
    /// 从持久化存储加载订单
    private func ko_loadOrders() -> [[String: Any]] {
        /* 原实现保留：
        guard let ordersArray = UserDefaults.standard.array(forKey: "orders") as? [[String: Any]] else {
            return []
        }
        return ordersArray
        */
        let storage = UserDefaults.standard
        let storageKey = "orders"
        let retrievedData = storage.array(forKey: storageKey)
        
        if retrievedData == nil {
            return []
        }
        
        let typedOrders = retrievedData as? [[String: Any]]
        return typedOrders ?? []
    }
    
    private func ko_createLog(key: String) {
        /* 原实现保留：
        if ko_logData.keys.contains(key) {
            return
        }
        var map: [String: Any] = [:]
        map["event"] = ""
        map["resultCode"] = 0
        map["result"] = ""
        map["code"] = ""
        map["orderId"] = ""
        map["durationTime"] = 0
        map["elapsedTime"] = 0
        map["uuid"] = key
        map["tm"] = 0
        map["sec_id"] = 0
        ko_logData[key] = map
        */
        let exists = ko_logData[key] != nil
        if exists {
            return
        }
        
        var logEntry: [String: Any] = [:]
        for fieldConfig in ko_logFieldConfig {
            let fieldName = fieldConfig["name"] as! String
            let fieldValue = fieldConfig["value"]!
            logEntry[fieldName] = fieldValue
        }
        logEntry["uuid"] = key
        ko_logData[key] = logEntry
    }
    
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void )) {
        /* 原实现保留：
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
        */
        ko_createLog(key: key)
        
        var logEntry = ko_logData[key]!
        let timestampInfo = ko_calculateTimestamp(logEntry)
        logEntry["tm"] = timestampInfo["current"]
        logEntry["elapsedTime"] = timestampInfo["elapsed"]
        logEntry["sec_id"] = timestampInfo["sequence"]
        
        action(&logEntry)
        
        logEntry = ko_normalizeLogResult(logEntry)
        ko_logData[key] = logEntry
        ko_emitLogOutput(logEntry)
    }
    
    /// 执行订单操作（策略模式）
    private func ko_executeOrderOperation(_ operation: () -> Void, completion: (Bool) -> Void) {
        ko_ordersLock.lock()
        operation()
        ko_ordersLock.unlock()
        completion(true)
    }
    
    /// 持久化订单数据
    private func ko_persistOrderData() {
        let defaults = UserDefaults.standard
        let key = "orders"
        defaults.set(ko_orders, forKey: key)
    }
    
    /// 匹配商品代码
    private func ko_matchGoodsCode(_ order: [String: Any], code: String) -> Bool {
        let goodsCode = order["goodsCode"] as? String
        let codeValue = goodsCode ?? ""
        return codeValue == code
    }
    
    /// 根据条件查找订单
    private func ko_findOrderWithCondition(_ condition: ([String: Any]) -> Bool) -> [String: Any]? {
        ko_ordersLock.lock()
        var foundOrder: [String: Any]?
        for order in ko_orders {
            if condition(order) {
                foundOrder = order
                break
            }
        }
        ko_ordersLock.unlock()
        return foundOrder
    }
    
    /// 设置日志配置
    private func ko_setupLogConfiguration() {
        ko_logFieldConfig.append(["name": "event", "value": ""])
        ko_logFieldConfig.append(["name": "resultCode", "value": 0])
        ko_logFieldConfig.append(["name": "result", "value": ""])
        ko_logFieldConfig.append(["name": "code", "value": ""])
        ko_logFieldConfig.append(["name": "orderId", "value": ""])
        ko_logFieldConfig.append(["name": "durationTime", "value": 0])
        ko_logFieldConfig.append(["name": "elapsedTime", "value": 0])
        ko_logFieldConfig.append(["name": "tm", "value": 0])
        ko_logFieldConfig.append(["name": "sec_id", "value": 0])
    }
    
    /// 计算时间戳信息
    private func ko_calculateTimestamp(_ logEntry: [String: Any]) -> [String: Int] {
        let nowMillis = Int(Date().timeIntervalSince1970 * 1000)
        let previousTime = logEntry["tm"] as! Int
        
        var info: [String: Int] = [:]
        info["current"] = nowMillis
        
        if previousTime == 0 {
            info["elapsed"] = 0
            info["sequence"] = 0
        } else {
            info["elapsed"] = nowMillis - previousTime
            let prevSeq = logEntry["sec_id"] as! Int
            info["sequence"] = prevSeq + 1
        }
        
        return info
    }
    
    /// 规范化日志结果
    private func ko_normalizeLogResult(_ entry: [String: Any]) -> [String: Any] {
        var normalized = entry
        if let resultDict = entry["result"] as? [String: Any] {
            var parts: [String] = []
            for (k, v) in resultDict {
                let combined = k + ": " + String(describing: v)
                parts.append(combined)
            }
            let joined = parts.joined(separator: ", ")
            normalized["result"] = joined
        }
        return normalized
    }
    
    /// 发送日志输出
    private func ko_emitLogOutput(_ logEntry: [String: Any]) {
        let serialized = try? JSONSerialization.data(withJSONObject: logEntry, options: [.fragmentsAllowed])
        if serialized == nil {
            return
        }
        
        let jsonString = String(data: serialized!, encoding: .utf8)
        if let output = jsonString {
            ko_addLog?(output)
        }
    }
}
