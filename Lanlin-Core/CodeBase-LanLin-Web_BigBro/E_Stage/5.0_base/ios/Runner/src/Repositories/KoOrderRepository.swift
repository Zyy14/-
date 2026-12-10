import Foundation

public class KoOrderRepository {

    private var ko_orders: [[String: Any]] = []
    private let ko_ordersLock = NSLock()
    private var ko_logData: [String: [String: Any]] = [:]

    var ko_addLog: ((String) -> Void)?

    init() {
        ko_orders = Self.ko_loadOrdersFromDefaults()
    }

    func ko_addOrder(_ order: [String: Any]) {
        ko_performOrdersLocked {
            ko_orders.append(order)
            ko_persistOrders()
        }
    }

    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_orders.first { (($0["goodsCode"] as? String) ?? "") == goodsCode }
        }
    }

    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_orders.last { (($0["goodsCode"] as? String) ?? "") == goodsCode }
        }
    }

    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_orders.first { (($0["orderNo"] as? String) ?? "") == orderNo }
        }
    }

    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_performOrdersLocked {
            if let index = ko_orders.firstIndex(where: { (($0["goodsCode"] as? String) ?? "") == goodsCode }) {
                ko_orders.remove(at: index)
                ko_persistOrders()
            }
        }
    }

    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_performOrdersLocked {
            if let index = ko_orders.firstIndex(where: { (($0["orderNo"] as? String) ?? "") == orderNo }) {
                ko_orders.remove(at: index)
                ko_persistOrders()
            }
        }
    }

    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void)) {
        ko_ensureLogEntry(for: key)

        var map = ko_logData[key]!
        let currentTm = Int(Date().timeIntervalSince1970 * 1000)
        ko_advanceLogTimestamp(map: &map, currentTm: currentTm)

        action(&map)
        ko_stringifyLogResult(&map)
        ko_logData[key] = map
        ko_emitLogLine(for: map)
    }

    // MARK: - Private

    private static func ko_loadOrdersFromDefaults() -> [[String: Any]] {
        guard let ordersArray = KoStorageAdapter.ko_shared.ko_load(forKey: "orders") as? [[String: Any]] else {
            return []
        }
        return ordersArray
    }

    private func ko_performOrdersLocked<T>(_ work: () -> T) -> T {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return work()
    }

    private func ko_persistOrders() {
        KoStorageAdapter.ko_shared.ko_save(ko_orders, forKey: "orders")
    }

    private func ko_ensureLogEntry(for key: String) {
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
    }

    private func ko_advanceLogTimestamp(map: inout [String: Any], currentTm: Int) {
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

    private func ko_stringifyLogResult(_ map: inout [String: Any]) {
        if let result = map["result"] as? [String: Any] {
            let joined = result.map { $0 + ": " + String(describing: $1) }.joined(separator: ", ")
            map["result"] = joined
        }
    }

    private func ko_emitLogLine(for map: [String: Any]) {
        if let jsonData = KoJSONAdapter.ko_toData(map),
           let jsonStr = String(data: jsonData, encoding: .utf8) {
            ko_addLog?(jsonStr)
        }
    }
}
