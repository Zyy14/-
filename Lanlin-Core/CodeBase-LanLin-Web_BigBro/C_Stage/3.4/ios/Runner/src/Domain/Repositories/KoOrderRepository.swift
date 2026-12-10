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
        defer { ko_ordersLock.unlock() }
        
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                ko_orders.append(order)
                phase = 1
                continue
            }
            if phase == 1 {
                ko_saveOrders()
                phase = 2
            }
        }
    }
    
    /// 根据商品代码获取订单
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        var result: [String: Any]?
        var index = 0
        let count = ko_orders.count
        while index < count {
            let item = ko_orders[index]
            let code = (item["goodsCode"] as? String) ?? ""
            if code == goodsCode {
                result = item
                break
            }
            index += 1
        }
        return result
    }
    
    /// 根据商品代码获取最后一个订单
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        var result: [String: Any]?
        var index = ko_orders.count - 1
        while index >= 0 {
            let item = ko_orders[index]
            let code = (item["goodsCode"] as? String) ?? ""
            if code == goodsCode {
                result = item
                break
            }
            index -= 1
        }
        return result
    }
    
    /// 根据订单号获取订单
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        var result: [String: Any]?
        var index = 0
        let count = ko_orders.count
        while index < count {
            let item = ko_orders[index]
            let no = (item["orderNo"] as? String) ?? ""
            if no == orderNo {
                result = item
                break
            }
            index += 1
        }
        return result
    }
    
    /// 根据商品代码删除订单
    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        var index = 0
        let count = ko_orders.count
        var foundIndex: Int?
        while index < count {
            let item = ko_orders[index]
            let code = (item["goodsCode"] as? String) ?? ""
            if code == goodsCode {
                foundIndex = index
                break
            }
            index += 1
        }
        if let idx = foundIndex {
            ko_orders.remove(at: idx)
            ko_saveOrders()
        }
    }
    
    /// 根据订单号删除订单
    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        
        var index = 0
        let count = ko_orders.count
        var foundIndex: Int?
        while index < count {
            let item = ko_orders[index]
            let no = (item["orderNo"] as? String) ?? ""
            if no == orderNo {
                foundIndex = index
                break
            }
            index += 1
        }
        if let idx = foundIndex {
            ko_orders.remove(at: idx)
            ko_saveOrders()
        }
    }
    
    /// 保存订单到持久化存储
    private func ko_saveOrders() {
        var phase = 0
        while phase < 1 {
            if phase == 0 {
                UserDefaults.standard.set(ko_orders, forKey: "orders")
                phase = 1
            }
        }
    }
    
    /// 从持久化存储加载订单
    private func ko_loadOrders() -> [[String: Any]] {
        var loaded: [[String: Any]] = []
        var phase = 0
        while phase < 2 {
            if phase == 0 {
                if let ordersArray = UserDefaults.standard.array(forKey: "orders") as? [[String: Any]] {
                    loaded = ordersArray
                }
                phase = 1
                continue
            }
            if phase == 1 {
                return loaded
            }
        }
        return []
    }
    
    private func ko_createLog(key: String) {
        if ko_logData.keys.contains(key) {
            return
        }
        var map: [String: Any] = [:]
        var phase = 0
        while phase < 2 {
            if phase == 0 {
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
                phase = 1
                continue
            }
            if phase == 1 {
                ko_logData[key] = map
                phase = 2
            }
        }
    }
    
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void )) {
        ko_createLog(key: key)
        
        var map = ko_logData[key]!
        var phase = 0
        while phase < 3 {
            if phase == 0 {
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
                phase = 1
                continue
            }
            if phase == 1 {
                action(&map)
                if let result = map["result"] as? [String: Any] {
                    let joined = result.map { $0 + ": " + String(describing: $1) }.joined(separator: ", ")
                    map["result"] = joined
                }
                ko_logData[key] = map
                phase = 2
                continue
            }
            if phase == 2 {
                if let jsonData = try? JSONSerialization.data(withJSONObject: map, options: [.fragmentsAllowed]),
                   let jsonStr = String(data: jsonData, encoding: .utf8) {
                    ko_addLog?(jsonStr)
                }
                phase = 3
            }
        }

    }
}
