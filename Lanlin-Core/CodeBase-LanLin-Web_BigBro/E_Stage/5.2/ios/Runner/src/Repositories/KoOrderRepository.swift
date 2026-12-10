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
            ko_orders = ko_orders + [order]
            ko_persistOrders()
        }
    }

    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_orders.reduce(nil as [String: Any]?) { partial, item in
                if partial != nil { return partial }
                return (((item["goodsCode"] as? String) ?? "") == goodsCode) ? item : nil
            }
        }
    }

    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            guard let idx = ko_orders.lastIndex(where: { (($0["goodsCode"] as? String) ?? "") == goodsCode }) else {
                return nil
            }
            return ko_orders[idx]
        }
    }

    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_orders.firstIndex { (($0["orderNo"] as? String) ?? "") == orderNo }
                .map { ko_orders[$0] }
        }
    }

    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        var removed = false
        let remaining = ko_orders.filter { item in
            if removed { return true }
            if ((item["goodsCode"] as? String) ?? "") == goodsCode {
                removed = true
                return false
            }
            return true
        }
        guard removed else { return }
        ko_orders = remaining
        ko_persistOrders()
    }

    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_performOrdersLocked {
            guard let hit = ko_orders.enumerated().first(where: { (($0.element["orderNo"] as? String) ?? "") == orderNo }) else {
                return
            }
            ko_orders.remove(at: hit.offset)
            ko_persistOrders()
        }
    }

    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void)) {
        var working = ko_beginLogStep(for: key)
        action(&working)
        ko_finishLogStep(key: key, map: working)
    }

    // MARK: - Private

    private static func ko_loadOrdersFromDefaults() -> [[String: Any]] {
        switch KoStorageAdapter.ko_shared.ko_load(forKey: "orders") {
        case let stored as [[String: Any]]:
            return stored
        default:
            return []
        }
    }

    private func ko_performOrdersLocked<T>(_ work: () -> T) -> T {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return work()
    }

    private func ko_persistOrders() {
        KoStorageAdapter.ko_shared.ko_save(ko_orders, forKey: "orders")
    }

    // Loads or seeds the log entry and stamps the current step timing before mutation.
    private func ko_beginLogStep(for key: String) -> [String: Any] {
        ko_ensureLogEntry(for: key)
        var map = ko_logData[key]!
        ko_advanceLogTimestamp(map: &map, currentTm: Int(Date().timeIntervalSince1970 * 1000))
        return map
    }

    // Normalizes the result field, persists the step in memory, then emits it downstream.
    private func ko_finishLogStep(key: String, map: [String: Any]) {
        var snapshot = map
        ko_stringifyLogResult(&snapshot)
        ko_logData[key] = snapshot
        ko_emitLogLine(for: snapshot)
    }

    private func ko_ensureLogEntry(for key: String) {
        guard ko_logData[key] == nil else { return }
        ko_logData[key] = [
            "event": "",
            "resultCode": 0,
            "result": "",
            "code": "",
            "orderId": "",
            "durationTime": 0,
            "elapsedTime": 0,
            "uuid": key,
            "tm": 0,
            "sec_id": 0
        ]
    }

    private func ko_advanceLogTimestamp(map: inout [String: Any], currentTm: Int) {
        let lastTm = map["tm"] as! Int
        map["tm"] = currentTm
        guard lastTm != 0 else {
            map["elapsedTime"] = 0
            map["sec_id"] = 0
            return
        }
        map["elapsedTime"] = currentTm - lastTm
        map["sec_id"] = (map["sec_id"] as! Int) + 1
    }

    private func ko_stringifyLogResult(_ map: inout [String: Any]) {
        guard let result = map["result"] as? [String: Any] else { return }
        let joined = result.map { $0 + ": " + String(describing: $1) }.joined(separator: ", ")
        map["result"] = joined
    }

    private func ko_emitLogLine(for map: [String: Any]) {
        guard let handler = ko_addLog else { return }
        guard let jsonStr = KoJSONAdapter.ko_toString(map) else { return }
        handler(jsonStr)
    }
}
