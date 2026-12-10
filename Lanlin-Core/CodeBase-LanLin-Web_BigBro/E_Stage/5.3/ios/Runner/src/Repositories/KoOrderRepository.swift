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
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        ko_orders = ko_orders + [order]
        ko_persistOrders()
    }

    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            for entry in ko_orders {
                let code = (entry["goodsCode"] as? String) ?? ""
                if code == goodsCode { return entry }
            }
            return nil
        }
    }

    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            var match: [String: Any]? = nil
            ko_orders.forEach { entry in
                if ((entry["goodsCode"] as? String) ?? "") == goodsCode {
                    match = entry
                }
            }
            return match
        }
    }

    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        for entry in ko_orders {
            if ((entry["orderNo"] as? String) ?? "") == orderNo {
                return entry
            }
        }
        return nil
    }

    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_performOrdersLocked {
            var result: [[String: Any]] = []
            var removed = false
            for entry in ko_orders {
                if !removed {
                    let code = (entry["goodsCode"] as? String) ?? ""
                    if code == goodsCode {
                        removed = true
                        continue
                    }
                }
                result.append(entry)
            }
            if removed {
                ko_orders = result
                ko_persistOrders()
            }
        }
    }

    func ko_removeOrder(byOrderNo orderNo: String) {
        ko_performOrdersLocked {
            var targetIdx: Int? = nil
            for i in ko_orders.indices {
                if (ko_orders[i]["orderNo"] as? String) ?? "" == orderNo {
                    targetIdx = i
                    break
                }
            }
            guard let idx = targetIdx else { return }
            let before = Array(ko_orders[ko_orders.startIndex..<idx])
            let after = Array(ko_orders[(idx + 1)..<ko_orders.endIndex])
            ko_orders = before + after
            ko_persistOrders()
        }
    }

    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void)) {
        ko_ensureLogEntry(for: key)
        let processed = ko_applyLogStep(ko_logData[key]!, action: action)
        ko_logData[key] = processed
        ko_emitLogLine(for: processed)
    }

    // MARK: - Private

    private static func ko_loadOrdersFromDefaults() -> [[String: Any]] {
        let raw = KoStorageAdapter.ko_shared.ko_load(forKey: "orders")
        if let parsed = raw as? [[String: Any]] {
            return parsed
        }
        return []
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
        guard ko_logData[key] == nil else { return }
        ko_logData[key] = ko_composeLogDefaults(uuid: key)
    }

    private func ko_advanceLogTimestamp(map: inout [String: Any], currentTm: Int) {
        let lastTm = map["tm"] as! Int
        let isFirst = lastTm == 0
        let elapsed = isFirst ? 0 : (currentTm - lastTm)
        let nextSec = isFirst ? 0 : ((map["sec_id"] as! Int) + 1)
        map["elapsedTime"] = elapsed
        map["tm"] = currentTm
        map["sec_id"] = nextSec
    }

    private func ko_stringifyLogResult(_ map: inout [String: Any]) {
        guard let result = map["result"] as? [String: Any] else { return }
        var parts: [String] = []
        for pair in result {
            parts.append(pair.key + ": " + String(describing: pair.value))
        }
        map["result"] = parts.joined(separator: ", ")
    }

    private func ko_emitLogLine(for map: [String: Any]) {
        let encoded = KoJSONAdapter.ko_toData(map)
        if encoded == nil { return }
        let output = String(data: encoded!, encoding: .utf8)
        if output == nil { return }
        ko_addLog?(output!)
    }

    // 执行日志步骤变换并返回处理后的字段映射
    private func ko_applyLogStep(_ base: [String: Any], action: (inout [String: Any]) -> Void) -> [String: Any] {
        var map = base
        let currentTm = Int(Date().timeIntervalSince1970 * 1000)
        ko_advanceLogTimestamp(map: &map, currentTm: currentTm)
        action(&map)
        ko_stringifyLogResult(&map)
        return map
    }

    // 构建日志条目默认字段集合
    private func ko_composeLogDefaults(uuid: String) -> [String: Any] {
        var fields: [String: Any] = [:]
        ["event", "result", "code", "orderId"].forEach { fields[$0] = "" }
        fields["resultCode"] = 0
        fields["durationTime"] = 0
        fields["elapsedTime"] = 0
        fields["uuid"] = uuid
        fields["tm"] = 0
        fields["sec_id"] = 0
        return fields
    }
}
