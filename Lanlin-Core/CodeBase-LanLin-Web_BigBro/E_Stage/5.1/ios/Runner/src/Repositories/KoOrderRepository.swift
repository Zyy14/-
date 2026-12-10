import Foundation

public class KoOrderRepository {

    private var ko_orders: [[String: Any]] = []
    private let ko_ordersLock = NSLock()
    private var ko_logData: [String: [String: Any]] = [:]
    private lazy var ko_logTemplate: [String: Any] = ko_buildDefaultLogTemplate()

    var ko_addLog: ((String) -> Void)?

    init() {
        ko_orders = Self.ko_loadOrdersFromDefaults()
    }

    func ko_addOrder(_ order: [String: Any]) {
        ko_performOrdersLocked {
            var snapshot = ko_orders
            snapshot.append(order)
            ko_orders = snapshot
            ko_persistOrders()
        }
    }

    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_orders.reduce(nil as [String: Any]?) { found, item in
                if found != nil { return found }
                let code = (item["goodsCode"] as? String) ?? ""
                return code == goodsCode ? item : nil
            }
        }
    }

    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            var result: [String: Any]? = nil
            for item in ko_orders {
                let code = (item["goodsCode"] as? String) ?? ""
                if code == goodsCode {
                    result = item
                }
            }
            return result
        }
    }

    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_orders.compactMap { item -> [String: Any]? in
                let no = (item["orderNo"] as? String) ?? ""
                guard no == orderNo else { return nil }
                return item
            }.first
        }
    }

    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_performOrdersLocked {
            var removed = false
            ko_orders = ko_orders.filter { item in
                if removed { return true }
                let code = (item["goodsCode"] as? String) ?? ""
                if code == goodsCode {
                    removed = true
                    return false
                }
                return true
            }
            if removed {
                ko_persistOrders()
            }
        }
    }

    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_performOrdersLocked {
            let target = ko_orders.enumerated().first { pair in
                ((pair.element["orderNo"] as? String) ?? "") == orderNo
            }
            guard let found = target else { return }
            var rebuilt: [[String: Any]] = []
            for (offset, element) in ko_orders.enumerated() {
                if offset != found.offset {
                    rebuilt.append(element)
                }
            }
            ko_orders = rebuilt
            ko_persistOrders()
        }
    }

    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void)) {
        var snapshot = ko_prepareLogSnapshot(key: key)
        action(&snapshot)
        ko_finalizeLogEntry(key: key, map: &snapshot)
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
        var entry = ko_logTemplate
        entry["uuid"] = key
        ko_logData[key] = entry
    }

    private func ko_advanceLogTimestamp(map: inout [String: Any], currentTm: Int) {
        let lastTm = map["tm"] as! Int
        let isFirstStep = lastTm == 0
        let elapsed = isFirstStep ? 0 : (currentTm - lastTm)
        let nextSec = isFirstStep ? 0 : ((map["sec_id"] as! Int) + 1)
        map["elapsedTime"] = elapsed
        map["tm"] = currentTm
        map["sec_id"] = nextSec
    }

    private func ko_stringifyLogResult(_ map: inout [String: Any]) {
        guard let result = map["result"] as? [String: Any] else { return }
        let parts = result.map { pair -> String in
            return pair.key + ": " + String(describing: pair.value)
        }
        map["result"] = parts.joined(separator: ", ")
    }

    private func ko_emitLogLine(for map: [String: Any]) {
        if let jsonData = KoJSONAdapter.ko_toData(map),
           let jsonStr = String(data: jsonData, encoding: .utf8) {
            ko_addLog?(jsonStr)
        }
    }

    /// 构建日志条目默认模板
    private func ko_buildDefaultLogTemplate() -> [String: Any] {
        var tpl: [String: Any] = [:]
        let textFields = ["event", "result", "code", "orderId", "uuid"]
        let numFields = ["resultCode", "durationTime", "elapsedTime", "tm", "sec_id"]
        for field in textFields {
            tpl[field] = ""
        }
        for field in numFields {
            tpl[field] = 0
        }
        return tpl
    }

    /// 确保日志条目存在并推进时间戳，返回就绪快照
    private func ko_prepareLogSnapshot(key: String) -> [String: Any] {
        ko_ensureLogEntry(for: key)
        var map = ko_logData[key]!
        let currentTm = Int(Date().timeIntervalSince1970 * 1000)
        ko_advanceLogTimestamp(map: &map, currentTm: currentTm)
        return map
    }

    /// 序列化结果字段并提交日志
    private func ko_finalizeLogEntry(key: String, map: inout [String: Any]) {
        ko_stringifyLogResult(&map)
        ko_logData[key] = map
        ko_emitLogLine(for: map)
    }
}
