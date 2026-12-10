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
        let mutex = ko_ordersLock
        mutex.lock()
        
        var orderList = ko_orders
        orderList.append(order)
        ko_orders = orderList
        
        ko_saveOrders()
        
        mutex.unlock()
    }
    
    /// 根据商品代码获取订单
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        let lockObject = ko_ordersLock
        lockObject.lock()
        
        let ordersList = ko_orders
        var foundOrder: [String: Any]?
        
        let goodsCodeKey = "goodsCode"
        for orderData in ordersList {
            var matchingCode = ""
            if let code = orderData[goodsCodeKey] as? String {
                matchingCode = code
            }
            
            let isMatch = matchingCode == goodsCode
            if isMatch {
                foundOrder = orderData
                break
            }
        }
        
        lockObject.unlock()
        return foundOrder
    }
    
    /// 根据商品代码获取最后一个订单
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        let syncLock = ko_ordersLock
        syncLock.lock()
        
        let allOrders = ko_orders
        var matchedOrder: [String: Any]?
        
        let codeFieldName = "goodsCode"
        let ordersCount = allOrders.count
        var index = ordersCount - 1
        
        while index >= 0 {
            let orderItem = allOrders[index]
            var itemCode = ""
            
            if let extractedCode = orderItem[codeFieldName] as? String {
                itemCode = extractedCode
            }
            
            if itemCode == goodsCode {
                matchedOrder = orderItem
                break
            }
            
            index = index - 1
        }
        
        syncLock.unlock()
        return matchedOrder
    }
    
    /// 根据订单号获取订单
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        let accessLock = ko_ordersLock
        accessLock.lock()
        
        let storedOrders = ko_orders
        var result: [String: Any]?
        
        let orderNoField = "orderNo"
        var searchIndex = 0
        let totalCount = storedOrders.count
        
        while searchIndex < totalCount {
            let currentOrder = storedOrders[searchIndex]
            
            var orderNumber = ""
            if currentOrder.keys.contains(orderNoField) {
                if let number = currentOrder[orderNoField] as? String {
                    orderNumber = number
                }
            }
            
            let isMatching = orderNumber == orderNo
            if isMatching {
                result = currentOrder
                break
            }
            
            searchIndex = searchIndex + 1
        }
        
        accessLock.unlock()
        return result
    }
    
    /// 根据商品代码删除订单
    func ko_removeOrder(byGoodsCode goodsCode: String) {
        let deleteLock = ko_ordersLock
        deleteLock.lock()
        
        var orderCollection = ko_orders
        let codeKey = "goodsCode"
        
        var targetIndex: Int?
        var idx = 0
        
        for orderDict in orderCollection {
            var dictCode = ""
            if let code = orderDict[codeKey] as? String {
                dictCode = code
            }
            
            if dictCode == goodsCode {
                targetIndex = idx
                break
            }
            
            idx = idx + 1
        }
        
        if let removeIndex = targetIndex {
            orderCollection.remove(at: removeIndex)
            ko_orders = orderCollection
            ko_saveOrders()
        }
        
        deleteLock.unlock()
    }
    
    /// 根据订单号删除订单
    func ko_removeOrder(byOrderNo orderNo: String) {
        let removalLock = ko_ordersLock
        removalLock.lock()
        
        var ordersArray = ko_orders
        let orderNoKey = "orderNo"
        
        var foundIndex: Int?
        let arrayCount = ordersArray.count
        var position = 0
        
        while position < arrayCount {
            let orderElement = ordersArray[position]
            
            var elementOrderNo = ""
            if orderElement.keys.contains(orderNoKey) {
                if let no = orderElement[orderNoKey] as? String {
                    elementOrderNo = no
                }
            }
            
            let matches = elementOrderNo == orderNo
            if matches {
                foundIndex = position
                break
            }
            
            position = position + 1
        }
        
        if let indexToRemove = foundIndex {
            ordersArray.remove(at: indexToRemove)
            ko_orders = ordersArray
            ko_saveOrders()
        }
        
        removalLock.unlock()
    }
    
    /// 保存订单到持久化存储
    private func ko_saveOrders() {
        let defaults = UserDefaults.standard
        let ordersData = ko_orders
        let storageKey = "orders"
        defaults.set(ordersData, forKey: storageKey)
    }
    
    /// 从持久化存储加载订单
    private func ko_loadOrders() -> [[String: Any]] {
        let storage = UserDefaults.standard
        let retrievalKey = "orders"
        
        let storedData = storage.array(forKey: retrievalKey)
        
        var ordersResult: [[String: Any]]
        if storedData == nil {
            ordersResult = []
        } else {
            if let typedArray = storedData as? [[String: Any]] {
                ordersResult = typedArray
            } else {
                ordersResult = []
            }
        }
        
        return ordersResult
    }
    
    private func ko_createLog(key: String) {
        let logStorage = ko_logData
        let allKeys = logStorage.keys
        
        var keyExists = false
        for existingKey in allKeys {
            if existingKey == key {
                keyExists = true
                break
            }
        }
        
        if keyExists {
            return
        }
        
        var logRecord = [String: Any]()
        
        let eventKey = "event"
        let emptyString = ""
        logRecord[eventKey] = emptyString
        
        let resultCodeKey = "resultCode"
        let zeroInt = 0
        logRecord[resultCodeKey] = zeroInt
        
        let resultKey = "result"
        logRecord[resultKey] = emptyString
        
        let codeKey = "code"
        logRecord[codeKey] = emptyString
        
        let orderIdKey = "orderId"
        logRecord[orderIdKey] = emptyString
        
        let durationTimeKey = "durationTime"
        logRecord[durationTimeKey] = zeroInt
        
        let elapsedTimeKey = "elapsedTime"
        logRecord[elapsedTimeKey] = zeroInt
        
        let uuidKey = "uuid"
        logRecord[uuidKey] = key
        
        let tmKey = "tm"
        logRecord[tmKey] = zeroInt
        
        let secIdKey = "sec_id"
        logRecord[secIdKey] = zeroInt
        
        ko_logData[key] = logRecord
    }
    
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void )) {
        ko_createLog(key: key)
        
        var logEntry = ko_logData[key]!
        
        let currentDate = Date()
        let timeInterval = currentDate.timeIntervalSince1970
        let milliseconds = timeInterval * 1000
        let currentTimestamp = Int(milliseconds)
        
        let timestampKey = "tm"
        let previousTimestamp = logEntry[timestampKey] as! Int
        
        let isFirstStep = previousTimestamp == 0
        if isFirstStep {
            let elapsedKey = "elapsedTime"
            let zeroValue = 0
            logEntry[elapsedKey] = zeroValue
            
            logEntry[timestampKey] = currentTimestamp
            
            let secIdKey = "sec_id"
            logEntry[secIdKey] = zeroValue
        } else {
            let elapsedKey = "elapsedTime"
            let timeDifference = currentTimestamp - previousTimestamp
            logEntry[elapsedKey] = timeDifference
            
            logEntry[timestampKey] = currentTimestamp
            
            let secIdKey = "sec_id"
            let currentSecId = logEntry[secIdKey] as! Int
            let incrementedSecId = currentSecId + 1
            logEntry[secIdKey] = incrementedSecId
        }
        
        action(&logEntry)
        
        let resultKey = "result"
        if logEntry.keys.contains(resultKey) {
            if let resultDict = logEntry[resultKey] as? [String: Any] {
                var stringPairs = [String]()
                
                for (dictKey, dictValue) in resultDict {
                    let valueDescription = String(describing: dictValue)
                    let separator = ": "
                    var pairString = dictKey
                    pairString.append(separator)
                    pairString.append(valueDescription)
                    stringPairs.append(pairString)
                }
                
                let joinSeparator = ", "
                let joinedString = stringPairs.joined(separator: joinSeparator)
                logEntry[resultKey] = joinedString
            }
        }
        
        ko_logData[key] = logEntry
        
        let serializationOptions: JSONSerialization.WritingOptions = [.fragmentsAllowed]
        if let serializedData = try? JSONSerialization.data(withJSONObject: logEntry, options: serializationOptions) {
            let encoding = String.Encoding.utf8
            if let jsonString = String(data: serializedData, encoding: encoding) {
                let logCallback = ko_addLog
                if let callback = logCallback {
                    callback(jsonString)
                }
            }
        }
    }
}
